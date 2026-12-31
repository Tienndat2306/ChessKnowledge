"""Export the reviewed synthetic turns as an offline, filterable audit page."""
from html import escape
import json
from pathlib import Path

from .score import HERE, STUDY, mark, rows, summarize

ROOT = HERE.parent / "results/ky_release"
ARMS = {"lexical": "Từ khóa", "hybrid": "Kết hợp E5", "off": "Tắt truy xuất"}
LABELS = {"supported":"Đủ ý", "partial":"Thiếu ý", "incorrect":"Sai kiến thức",
          "unrelated":"Lạc đề", "echo":"Lặp câu hỏi", "abstain":"Từ chối",
          "unverified":"Thiếu nguồn"}
HEAD = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Kiểm tra Master Ky · SK-06</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f4;color:#14312b;font:16px/1.55 system-ui}
main{max-width:970px;margin:auto;padding:20px}h1{line-height:1.2}p{margin:7px 0}
nav,section{display:flex;flex-wrap:wrap;gap:10px}nav{background:#133e35;padding:12px;border-radius:10px;
position:sticky;top:0;align-items:center;color:white}select{color:#12362f;font:inherit;padding:6px;
border:0;background:white;border-radius:6px;max-width:100%}article,details{background:white;padding:16px;
border:1px solid #d3e1da;border-radius:10px}article{flex:1 1 220px;margin:12px 0}
details{margin:10px 0;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600}
small{display:block;color:#496058}b{color:#8b3813}blockquote{margin:14px 0;padding:12px;
border-left:4px solid #387c69;background:#f4f8f7;white-space:pre-line}
@media(max-width:570px){nav{position:static}main{padding:12px}article{margin:0}section{margin:12px 0}}
</style><main><small>SENSEIKNOWLEDGE · 31/12/2026</small>
<h1>Master Ky trả lời thế nào?</h1>
<p>24 câu thử EN–VI trên 107 bài. Mỗi cấu hình có 16 câu có bài đích và 8 câu cần từ chối.
Các câu trả lời bên dưới dùng để kiểm tra lỗi, có thể chứa kiến thức sai.</p><section>"""
FILTER = """</section><nav>
<select id="arm" aria-label="Cấu hình"><option value="lexical">Từ khóa</option>
<option value="hybrid">Kết hợp E5</option><option value="off">Tắt truy xuất</option>
<option value="">Tất cả cấu hình</option></select>
<select id="lang" aria-label="Ngôn ngữ"><option value="">EN và VI</option>
<option value="vi">Tiếng Việt</option><option value="en">English</option></select>
<select id="issue" aria-label="Kết quả"><option value="">Mọi kết quả</option>
<option value="miss">Bỏ qua kho khi có bài</option><option value="wrong">Trích dẫn sai bài</option>
<option value="cited">Dẫn đúng bài</option><option value="risk">Lỗi nghiêm trọng</option>
<option value="gap">Thiếu nguồn</option><option value="pass">Đạt tiêu chí</option></select>
<strong id="n"></strong></nav>"""
END = """</main><script>
const fields = document.querySelectorAll('select');
function update(){
 let n=0;
 for(const item of document.querySelectorAll('details')){
  item.hidden=[...fields].some(s=>s.value && !item.dataset[s.id].split(' ').includes(s.value));
  if(!item.hidden)n++;
 }
 document.querySelector('#n').textContent=n+' lượt';
}
fields.forEach(s=>s.onchange=update);update();
</script></html>"""


def render():
    stats = summarize(ROOT)
    grades = json.loads((ROOT / "grades.json").read_bytes())
    pages = [HEAD]
    data = {}
    direct = {}
    for arm, name in ARMS.items():
        s = stats[arm]
        pages.append(f'<article><strong>{name}</strong><p>Dẫn đúng bài {s["citations"]}/16<br>'
                     f'Trả lời đủ ý {s["answers"]}/16<br>Từ chối đúng {s["abstentions"]}/8</p>'
                     f'<small>p95 {s["turn_ms"]["p95"]/1000:.2f} giây</small></article>')
        data[arm] = {r["id"]: r for r in rows(ROOT, arm)}
        direct[arm] = {r["id"]: r["hits"] for r in rows(ROOT, arm, "-direct")} if arm != "off" else {}
    pages.append(FILTER)
    for family, target, who, en, vi, rubric in STUDY["pairs"]:
        for lang, question in (("en", en), ("vi", vi)):
            key = family + "-" + lang
            for arm, name in ARMS.items():
                r = data[arm][key]
                grade = grades[arm][key]
                result = mark(r, grade)
                flags = {"miss":target and arm!="off" and "lookup" not in r,
                         "wrong":result["invalid_reference"], "cited":result["cited"],
                         "risk":grade["critical"], "gap":not target, "pass":result["pass_turn"]}
                issues = " ".join(k for k,v in flags.items() if v)
                status = [LABELS[grade["label"]]]
                if flags["wrong"]:
                    status.append("Trích dẫn sai bài")
                if not grade["address"]:
                    status.append("Sai xưng hô")
                if flags["risk"]:
                    status.append("Nghiêm trọng")
                probe = ", ".join(direct[arm].get(key, [])) or "—"
                refs = ", ".join(r["refs"]) or "—"
                pages.append(f'<details data-arm="{arm}" data-lang="{lang}" data-issue="{issues}">'
                    f'<summary><small>{name} · {key} · {r["path"]} · {r["ms"]/1000:.2f} s</small>'
                    f'{escape(question)}<br><b>{" · ".join(status)}</b></summary>'
                    f'<blockquote lang="{lang}">{escape(r["reply"])}</blockquote>'
                    f'<p>Tiêu chí · {escape(rubric)}</p><small>Bài đích · {escape(target or "Không có")}'
                    f'<br>API trực tiếp · {escape(probe)}<br>Ky gửi · {escape(r.get("lookup", "Không gọi kho"))}'
                    f'<br>Trích dẫn · {escape(refs)}<br>Phản hồi · {escape(r["source"])}</small></details>')
    return "".join(pages) + END


if __name__ == "__main__":
    (ROOT / "index.html").write_text(render(), encoding="utf8", newline="\n")
