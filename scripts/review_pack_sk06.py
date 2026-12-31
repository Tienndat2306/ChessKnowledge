"""Render the current pending teaching pairs for local human review, without database writes."""
import hashlib
from html import escape
import json
import sys

import chess
from sqlalchemy import create_engine, text

from senseiknowledge.review import publication
from senseiknowledge.settings import database_url

PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>SK-06 · Kiểm duyệt EN–VI</title>
<style>
*{box-sizing:border-box}body{background:#f2f6f5;color:#173534;margin:0;font:16px/1.6 system-ui}
main{max-width:1200px;margin:auto;padding:16px}nav{position:sticky;top:0;background:#143e39;color:white;padding:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
article{background:white;border-radius:14px;padding:20px;margin:20px 0;overflow-wrap:anywhere}
h1,h2,h3,p{margin:0 0 10px}h2{font-size:20px}h3{font-size:16px;color:#25695c}p{white-space:pre-line}
input,select,button{font:inherit;border:1px solid #789794;border-radius:6px;background:white;color:#143e39;padding:6px 10px;max-width:100%}
button{cursor:pointer}small{color:#44625d;display:block}section{display:grid;gap:22px;grid-template-columns:224px 1fr 1fr}
figure{margin:0;text-align:center}.board{display:grid;grid-template-columns:repeat(8,1fr);margin-bottom:6px}
.board span{font:22px/28px "Segoe UI Symbol",serif;background:#f7ecd2;color:#101814}.board .dark{background:#87a99b}
footer{border-top:1px solid #c8dbd9;margin-top:12px;padding-top:8px}
@media(max-width:900px){section{grid-template-columns:1fr}figure{width:224px;max-width:100%}}
@media print{nav,button{display:none}article{break-inside:avoid}}
</style>
<main><h1>SK-06 · Phiếu đọc EN–VI</h1>
<p>Đối chiếu thế cờ, lập luận, khả năng áp dụng, bản dịch và nguồn của từng cặp. Bàn cờ đặt Trắng ở dưới. Dùng các mũi tên để phát lại. Phiếu chỉ để đọc trên máy, không ghi quyết định hay phát hành.</p>
<nav><select id="group" aria-label="Nhóm"><option value="">Tất cả</option><option value="wiki">Wikimedia</option><option value="routine">Lichess thông thường</option><option value="priority">Lichess ưu tiên</option></select>
<input id="query" type="search" placeholder="Tên hoặc mã bài" aria-label="Tìm bài"><strong id="total"></strong></nav>"""
SCRIPT = """
<script>
const $=id=>document.getElementById(id);
const articles=[...document.querySelectorAll('article')];
function filter(){
 let n=0;
 for(const item of articles){
  item.hidden=!!(($('group').value && item.dataset.group!==$('group').value) ||
    !item.querySelector('h2').textContent.toLowerCase().includes($('query').value.trim().toLowerCase()));
  if(!item.hidden)n++;
 }
 $('total').textContent=n+' / '+articles.length+' cặp';
}
$('group').onchange=$('query').oninput=filter;
for(const fig of document.querySelectorAll('figure')){
 const steps=JSON.parse(fig.dataset.steps),board=fig.querySelector('.board');
 const [back,next]=fig.querySelectorAll('button');
 let index=0;
 function draw(){
  board.replaceChildren();
  const [pos,label]=steps[index];
  for(let i=0;i<64;i++){
   const cell=document.createElement('span');
   cell.textContent=pos[i];
   cell.title='abcdefgh'[i%8]+(8-Math.floor(i/8));
   if((Math.floor(i/8)+i)%2)cell.className='dark';
   board.append(cell);
  }
  back.disabled=index===0; next.disabled=index===steps.length-1;
  fig.querySelector('b').textContent=label;
 }
 back.onclick=()=>{index--;draw()};next.onclick=()=>{index++;draw()};draw();
}
filter();
</script></main></html>
"""


def steps(row):
    board = chess.Board(row["start_fen"])
    def state():
        return "".join(piece.unicode_symbol() if (piece := board.piece_at(sq)) else " "
                       for sq in chess.SQUARES_180)
    result = [(state(), "Trắng đi" if board.turn else "Đen đi")]
    for i, move in enumerate(row["moves_uci"], 1):
        board.push(board.parse_uci(move))
        result.append((state(), f"{i}. {row['moves_san'][i-1]}"))
    return result


def packet(conn):
    queue = conn.execute(text("""
        SELECT q.* FROM teaching_queue q JOIN eligible_sources s USING(source_id)
        WHERE q.outcome='pending' AND q.same_example AND q.en_status='validated'
          AND q.vi_status='validated' AND s.permission_evidence <> 'Demo-only'
        ORDER BY (q.signals->>'puzzle' IS NOT NULL),q.priority,q.concept_id
    """)).mappings().all()
    html = [PAGE]
    stamps = {}
    for i, q in enumerate(queue, 1):
        pair = publication.check_pair(conn, q["concept_id"])
        en, vi = pair
        group = ("priority" if q["priority"] else "routine") if q["signals"].get("puzzle") else "wiki"
        stamps[q["concept_id"]] = dict(group=group, token=publication.stamp(q, pair))
        board = escape(json.dumps(steps(en), ensure_ascii=False))
        title = escape(f"{i}. {vi['title']} / {en['title']}")
        html.append(f'<article data-group="{group}"><h2>{title}</h2><section>'
                    f'<figure data-steps="{board}"><div class="board"></div>'
                    '<button aria-label="Nước trước">←</button> <b></b> '
                    '<button aria-label="Nước sau">→</button></figure>')
        for row in (vi, en):
            lang = row["language"]
            html.append(f'<div lang="{lang}"><h3>{lang.upper()} · v{row["revision"]}</h3>'
                        f'<p>{escape(row["payload"]["text"])}</p></div>')
        html.append(f'</section><footer>{escape(" ".join(en["moves_san"]))}'
                    f'<small>{escape(q["concept_id"])} · {escape(en["attribution"])}</small>'
                    f'<small>{escape(en["permission_evidence"])}</small></footer></article>')
    raw = json.dumps(stamps, sort_keys=True).encode()
    html.insert(1, f'<small>Phiếu {hashlib.sha256(raw).hexdigest()[:12]}</small>')
    return "".join(html) + SCRIPT, stamps


if __name__ == "__main__":
    with create_engine(database_url(), isolation_level="REPEATABLE READ").begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        html, stamps = packet(conn)
        sys.stdout.buffer.write(json.dumps(dict(html=html, stamps=stamps)).encode())
