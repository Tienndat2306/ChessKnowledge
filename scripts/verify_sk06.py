"""Exercise the separate reviewer app against a disposable database and the real read API."""
import argparse
import os
from pathlib import Path
import tempfile
import time
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright

from demo_sk06 import seed_preview
from verify_sk01 import verify


def check_dashboard(compose, port, read_token, admin_password, root):
    seed_preview(compose, root)
    compose("up", "-d", "knowledge-admin")
    host, admin_port = compose("port", "knowledge-admin", "8092", capture=True).strip().rsplit(":", 1)
    assert host == "127.0.0.1" and int(admin_port)
    url = f"http://{host}:{admin_port}/"
    with httpx.Client(trust_env=False, timeout=5) as client:
        for _ in range(50):
            try:
                if client.get(url).is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(.25)
        else:
            raise RuntimeError("Dashboard did not start")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            try:
                page = browser.new_page(viewport=dict(width=1440, height=950))
                run_review(page, url, admin_password, client, port, read_token, compose)
            finally:
                browser.close()


def run_review(page, url, password, client, port, token, compose):
    models = os.getenv("SK_TEST_MODELS") == "1"
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)
    find = page.locator
    query = "bẫy khai cuộc"

    def revision():
        result = client.post(f"http://127.0.0.1:{port}/v1/retrieve",
                             headers={"Authorization": "Bearer " + token},
                             json=dict(request_id=uuid4().hex, language="vi", domain="chess", query=query))
        return result.raise_for_status().json()["hits"][0]["revision"]

    def submit():
        find("#decision [name=reason]").fill("Temporary browser check")
        with page.expect_response(lambda r: r.url.endswith(("/admin/change", "/admin/operate"))) as response:
            find("#decision button[type=submit]").click()
        assert response.value.ok, response.value.text()
        expect(find("#decision")).not_to_be_visible()

    def navigate(section):
        if find("#menu").is_visible():
            find("#menu").click()
        find(f'#nav [data-key="{section}"]').click()

    def fits(width):
        page.set_viewport_size(dict(width=width, height=850))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width

    page.goto(url + "?lang=en")
    expect(find("#signin h2")).to_have_text("Sign in")
    find('#signin [data-key="vi"]').click()
    expect(find("#signin h2")).to_have_text("Đăng nhập")
    page.goto(url)
    expect(find("html")).to_have_attribute("lang", "vi")
    expect(find("#signin [name=name]")).to_have_value("Admin")
    expect(find("#signin [name=name]")).not_to_be_editable()
    expect(find("#signin [name=password]")).to_have_attribute("autocomplete", "current-password")
    find("#signin [name=password]").fill(password)
    find("#signin button.primary").click()
    find("#reader h2").wait_for()
    expect(find("#account b")).to_have_text("Admin")
    expect(find(".metrics strong")).to_have_text(["6", "12", "6", "0"])
    expect(find(".queue .total")).to_have_text("6")
    expect(find(".item-copy b[lang=vi]")).to_have_count(6)
    find('[aria-label="Nước sau"]').click()
    expect(find("#replay .line small")).to_contain_text("1 /")
    find('#reader [data-key=engine]').click()
    expect(find("#analysisResult dd").first).to_contain_text("Stockfish", timeout=20000)
    page.keyboard.press("Escape")
    original = find("#reader h2").inner_text()
    find('header [data-key="en"]').click()
    expect(find("#reader h2")).to_have_attribute("lang", "en")
    expect(find("#view h1")).to_have_text("Knowledge library")
    expect(find(".item-copy b[lang=en]")).to_have_count(6)
    expect(find(".item")).to_have_count(6)
    find(".metrics [data-act=editions]").click()
    expect(find("#modal dd")).to_have_text(["6", "6"])
    page.keyboard.press("Escape")
    find(".metrics [data-key=missing]").click()
    expect(find(".item")).to_have_count(0)
    find(".metrics [data-key=bilingual]").click()
    expect(find(".item")).to_have_count(6)
    find("#filter [name=q]").fill("Tốt thông")
    find("#filter [name=q]").press("Enter")
    expect(find(".item")).to_have_count(4)
    pawn = find(".item").filter(has=page.get_by_text("Passed pawn", exact=True))
    pawn.click()
    expect(find("#reader h2")).to_have_text("Passed pawn")
    find('.translationBar [data-key$=".vi/1"]').click()
    expect(find("#reader h2")).to_have_text("Tốt thông")
    expect(find("html")).to_have_attribute("lang", "en")
    expect(find("#filter [name=q]")).to_have_value("Tốt thông")
    expect(find("#filter [name=language]")).to_have_value("bilingual")
    expect(find(".item[aria-pressed=true] b")).to_have_text("Passed pawn")
    expect(find(".item-copy b[lang=en]")).to_have_count(4)
    find('.translationBar [data-key$=".en/1"]').click()
    expect(find("#reader h2")).to_have_text("Passed pawn")
    find('.metrics [data-key=""]').click()
    expect(find(".item")).to_have_count(6)
    expect(find("#reader h2")).to_have_attribute("lang", "en")
    print("Six grouped lessons, bilingual search and independent document switching passed", flush=True)
    find("#reader [data-act=compare]").click()
    expect(find("#modal .comparison")).to_have_count(2)
    expect(find("#modal")).to_contain_text(original)
    page.keyboard.press("Escape")
    find('header [data-key="vi"]').click()
    expect(find("#reader h2")).to_have_text(original)
    for width in (320, 390, 768, 1440):
        fits(width)
        assert find(".search button").evaluate("el => el.offsetHeight === el.previousElementSibling.offsetHeight")
    navigate("inspect")
    expect(find("#probe [name=language]")).to_have_value("vi")
    find("#probe [name=address]").select_option("con")
    find("#probe [name=query]").fill(query)
    find("#probe button").click()
    find(".hit").first.wait_for()
    expect(find(".evidence")).to_contain_text("để con tham khảo [1]")
    expect(find(".evidence small")).to_contain_text("original.openings")
    fits(390)
    fits(1440)
    find('header [data-key="en"]').click()
    expect(find("#probe [name=language]")).to_have_value("en")
    expect(find("#probe [name=address]")).to_be_disabled()
    expect(find(".hit")).to_have_count(0)
    find("#probe [name=query]").fill("Scholar's Mate")
    find("#probe button").click()
    expect(find(".hit .body").first).to_have_attribute("lang", "en")
    expect(find(".evidence")).to_contain_text("for you [1]")
    find("#probe [name=query]").fill("What percentage of games end in Scholar's Mate?")
    find("#probe button").click()
    expect(find(".evidence")).to_contain_text("Insufficient evidence")
    expect(find(".evidence small")).to_have_count(0)
    find('header [data-key="vi"]').click()
    expect(find("#probe [name=language]")).to_have_value("vi")
    find("#probe [name=query]").fill(query)
    find("#probe button").click()
    find(".hit [data-act=open]").click()
    find("#reader [data-act=edit]").click()
    content = find("#decision [name=text]")
    content.fill("Bản thử. " + content.input_value())
    submit()
    find("#reader [data-act=validate]").click()
    expect(find(".metrics strong")).to_have_text(["6", "12", "6", "0"])
    expect(find(".item")).to_have_count(6)
    find("#reader [data-act=approve]").click()
    submit()
    find("#reader [data-act=publish]").wait_for()
    assert revision() == 1
    find("#reader [data-act=publish]").click()
    submit()
    find("#reader [data-act=withdraw]").wait_for()
    assert revision() == 2
    navigate("releases")
    find(".catalog .row button").nth(1).click()
    find("#modal [data-act=rollback]").click()
    submit()
    assert revision() == 1
    print("Chrome correction, scoped publication and rollback passed", flush=True)
    # Only synthetic reviews in the disposable project. Publish a pair in one release.
    navigate("lessons")
    find("#reader [data-act=approve]").click()
    submit()
    find("#reader [data-act=publish]").wait_for()
    find('header [data-key="en"]').click()
    expect(find("#reader h2")).to_have_attribute("lang", "en")
    find("#reader [data-act=approve]").click()
    submit()
    find("#reader [data-act=publish_pair]").click()
    submit()
    find("#reader [data-act=withdraw]").wait_for()
    expect(find(".translationBar small")).to_have_text(["Live", "Live"])
    release_ids = set()
    for language, subject in (("en", "Scholar's Mate defense"), ("vi", "chiếu hết bốn nước phòng thủ")):
        response = client.post(f"http://127.0.0.1:{port}/v1/retrieve",
                               headers={"Authorization": "Bearer " + token},
                               json=dict(request_id=uuid4().hex, language=language, domain="chess", query=subject))
        result = response.raise_for_status().json()
        hit, = result["hits"]
        assert hit["language"] == language and hit["concept_id"] == "chess.opening.scholars_mate_defense"
        release_ids.add(result["release_id"])
    assert len(release_ids) == 1
    print("Bilingual release and EN/VI API checks passed", flush=True)
    navigate("releases")
    expect(find("#view h1")).to_have_text("Releases")
    fits(390)
    find('header [data-key="vi"]').click()
    expect(find("#view h1")).to_have_text("Bản phát hành")
    for section in ("sources", "batches"):
        navigate(section)
        find(".catalog .row button").first.click()
        find("#modal").wait_for()
        fits(390)
        page.keyboard.press("Escape")
    navigate("schedules")
    find("[data-act=schedule]").click()
    find("#decision [name=mode]").select_option("now")
    submit()
    compose("run", "--rm", "-T", "--interactive=false", "--no-deps", "knowledge-scheduler",
            "python", "-m", "senseiknowledge.dashboard.scheduler", "--once")
    navigate("history")
    expect(find(".catalog")).to_contain_text("scheduler")
    fits(1440)
    navigate("intake")
    expect(find("#view h1")).to_have_text("Nhập dữ liệu")
    find("[data-act=intake-mode][data-key=web]").click()
    expect(find("#intakeForm button[type=submit]")).to_be_disabled()
    find("[data-act=intake-mode][data-key=file]").click()
    find("#intakeFile").set_input_files(dict(name="Chặn tốt.md", mimeType="text/markdown",
        buffer="Dùng vua chặn tốt thông.".encode()))
    expect(find("#intakeForm [name=title]")).to_have_value("Chặn tốt")
    find("#intakeForm [name=topic]").select_option("endgame")
    for field in ("owner", "attribution", "evidence"):
        find(f"#intakeForm [name={field}]").fill("Browser test")
    for field in ("storage", "display", "embedding"):
        find(f"#intakeForm [name={field}]").check()
    find('header [data-key="en"]').click()
    expect(find("#view h1")).to_have_text("Import data")
    expect(find("#intakeForm [name=language]")).to_have_value("vi")
    expect(find("#intakeForm [name=topic]")).to_have_value("endgame")
    for width in (1440, 768, 320):
        fits(width)
    find("#intakeForm button[type=submit]").click()
    expect(find("#importArea article")).to_contain_text("Dùng vua")
    fits(320)
    find("[data-act=intake-confirm]").click()
    expect(find("#importProgress h2")).to_have_text("Complete")
    fits(320)
    find("#importLessons button").click()
    expect(find("#reader h2")).to_have_text("Chặn tốt")
    find("#reader [data-act=translate]").click()
    if models:
        find("#translatePermission").check()
        find("#decision [data-key=machine_translation]").click()
        find("#suggestion .apply-draft").click(timeout=30000)
        draft = find("#decision [name=text]").input_value()
        assert draft and "▁" not in draft
    find("#decision [name=title]").fill("Blockading a pawn")
    find("#decision [name=text]").fill("Use your king to stop a passed pawn.")
    submit()
    find("#reader [data-act=validate]").click()
    find("#reader [data-act=approve]").wait_for()
    expect(find(".metrics strong")).to_have_text(["7", "14", "7", "0"])
    navigate("batches")
    find(".catalog .row").filter(has_text="ui-").first.locator("button").click()
    find("[data-act=intake-track]").click()
    expect(find("#importProgress h2")).to_have_text("Complete")
    find("[data-act=intake-new]").click()
    find("#intakeFile").set_input_files(dict(name="second.md", mimeType="text/markdown",
        buffer="Dùng vua chặn tốt thông.".encode()))
    expect(find("#intakeForm [name=title]")).to_have_value("second")
    for field in ("owner", "attribution", "evidence"):
        find(f"#intakeForm [name={field}]").fill("Duplicate check")
    find("#intakeForm [name=storage]").check()
    find("#intakeForm button[type=submit]").click()
    expect(find("#importArea")).to_contain_text("This exact file has already been imported.")
    expect(find("[data-act=intake-confirm]")).to_have_count(0)
    find("[data-act=intake-new]").click()
    find("#intakeForm").wait_for()
    find("#intakeFile").set_input_files(Path(__file__).resolve().parents[1]/"fixtures/intake/chapters.txt")
    expect(find("#intakeForm [name=title]")).to_have_value("chapters")
    for field in ("owner", "attribution", "evidence"):
        find(f"#intakeForm [name={field}]").fill("Processing test")
    for field in ("storage", "display", "embedding"):
        find(f"#intakeForm [name={field}]").check()
    find("#intakeForm button[type=submit]").click()
    expect(find("#importArea article")).to_have_count(2, timeout=20000)
    fits(320)
    find("[data-act=intake-confirm]").click()
    expect(find("#importProgress h2")).to_have_text("Complete", timeout=15000)
    find("#importLessons button").filter(has_text="Chương 2").click()
    if models:
        find("#reader [data-key=similarity]").click()
        expect(find("#analysisResult dd").first).to_have_text("1", timeout=45000)
        page.keyboard.press("Escape")
        print("Local translation and E5 comparison passed", flush=True)
    print("Stockfish, chapter detection and normalized import passed", flush=True)
    navigate("feeds")
    expect(find("#view h1")).to_have_text("Auto collection")
    find("[data-act=feed-add]").click()
    expect(find("#feedForm [name=mode]")).to_have_value("pause")
    find("#feedForm [name=kind]").select_option("wikipedia")
    find("#feedForm [name=targets]").fill("Chess\nChess opening")
    find("#feedForm [name=contact]").fill("operator@example.org")
    for field in ("owner","attribution","evidence"):
        find(f"#feedForm [name={field}]").fill("Browser test")
    for field in ("storage","fetch","chess"):
        find(f"#feedForm [name={field}]").check()
    fits(320)
    find('header [data-key="vi"]').click()
    expect(find("#view h1")).to_have_text("Thu thập tự động")
    expect(find("#feedForm [name=language]")).to_have_value("en")
    find("#feedForm button[type=submit]").click()
    expect(find(".feed-row")).to_have_count(2)
    expect(find(".feed-row").first).to_contain_text("Tạm dừng")
    for width in (320,768,1440):
        fits(width)
    find(".feed-row [data-act=schedule]").first.click()
    expect(find("#decision [name=mode]")).to_have_value("pause")
    page.keyboard.press("Escape")
    print("Chess feed registration, opt-in gates, EN/VI and paused schedule passed", flush=True)
    # A local fixture exercises the same archive, replay and revision flow without external calls.
    compose("exec", "-T", "-e", "SK_FEED_WEB=1", "knowledge-admin", "python", "-c", """
import zstandard
from pathlib import Path
from sqlalchemy import create_engine
from senseiknowledge import collection, review
from senseiknowledge.collection import connectors
from senseiknowledge.dashboard.feeds import Registration
from senseiknowledge.enrichment import enrich
from senseiknowledge.teaching_batch import upgrade
from senseiknowledge.settings import database_url
raw = b'Ui01,rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2,g2g4 d8h4,904,72,96,50,mate mateIn1,https://lichess.org/game/12345678#3,,\\n'
connectors.blocks = lambda *_: iter([zstandard.ZstdCompressor().compress(raw)])
db = create_engine(database_url())
policy = next(Registration(kind='lichess_archive', rows=1, source_id='ui.fixture', owner='Test',
    evidence='Temporary test', attribution='Test', storage=True, display=True, chess=True, fetch=True).policies())
with db.begin() as conn:
    collection.register(conn,policy)
collection.collect(db,Path('/data'),policy.source_id,'ui.puzzles')
with db.begin() as conn:
    review.validate(conn,'ui.puzzles')
assert enrich(db,Path('/data'),'ui.puzzles') == {'created':1}
assert upgrade(db,Path('/data'),'ui.puzzles',apply=True)[0]['result']=='created'
""")
    navigate("lessons")
    find("#filter [name=q]").fill("Ui01")
    find("#filter button").first.click()
    find("#items .item").filter(has_text="Ui01").click()
    find("#reader summary").filter(has_text="Lời giải và giải thích").click()
    expect(find("#reader .body").last).to_contain_text("Qh4#")
    expect(find("#replay .san")).to_contain_text("2... Qh4#")
    find("#reader summary").filter(has_text="Dữ kiện bài tập").click()
    expect(find("#reader")).to_contain_text("904 ± 72")
    find("#reader summary").filter(has_text="Stockfish").click()
    fits(320)
    find(".translationBar [data-act=select]").filter(has_text="EN").click()
    expect(find("#reader h2")).to_contain_text("Mating net")
    expect(find("#reader [data-act=approve]")).to_have_count(0)
    find("[data-act=assess]").click()
    expect(find("#assessment input")).to_have_count(4)
    expect(find("#assessment .screening")).to_contain_text("Qh4#")
    expect(find("#assessment textarea")).to_have_value("")
    find("#assessment [data-act=useAdvice]").click()
    assert "Qh4#" in find("#assessment textarea").input_value()
    expect(find("#assessment input:checked")).to_have_count(0)
    expect(find("#assessment select")).to_have_value("")
    fits(320)
    find("#assessment textarea").fill("Browser test revision request")
    expect(find("#assessment [data-act=useAdvice]")).to_be_disabled()
    find("#assessment [type=submit]").click()
    expect(find(".quality-panel")).to_contain_text("Cần chỉnh sửa")
    with page.expect_response(lambda r: "/admin/lessons?" in r.url and "quality_filter=revise" in r.url):
        find("#filter [name=quality]").select_option("revise")
    expect(find("#items .item")).to_have_count(1)
    expect(find("#filter [name=quality]")).to_have_value("revise")
    with page.expect_response(lambda r: "/admin/lessons?" in r.url and r.url.endswith("quality_filter=")):
        find("#filter [name=quality]").select_option(value="")
    expect(find("#filter [name=quality]")).to_have_value("")
    find("[data-act=assess]").click()
    for check in find("#assessment input").all():
        check.check()
    find("#assessment textarea").fill("Disposable test only")
    find("#assessment [type=submit]").click()
    expect(find("#reader [data-act=approve]")).to_be_visible()
    find("[data-act=assess]").click()
    expect(find("#assessment select")).to_have_value("")
    find("#assessment select").select_option(index=1)
    find("#assessment textarea").fill("Verified both languages and attribution on test data")
    find("#assessment [type=submit]").click()
    expect(find("#reader [data-act=publish_pair]")).to_be_visible()
    navigate("releases")
    expect(find("#publication input")).to_have_count(1)
    expect(find("#publication button")).to_be_disabled()
    find("#publication input").check()
    fits(320)
    find("#publication button").click()
    expect(find("#confirmSet")).to_contain_text("Ui01")
    find("#confirmSet textarea").fill("Disposable bilingual release")
    find("#confirmSet [type=submit]").click()
    expect(find("#publication")).to_have_count(0)
    expect(find(".catalog")).to_contain_text("teaching:1")
    print("Explicit pair approval and selected release passed", flush=True)
    print("Bilingual quality rubric, revision request and approval gate passed", flush=True)
    print("Enriched EN/VI puzzle, black move numbers and engine evidence passed", flush=True)
    print("File preview, permission, import, bilingual draft and review queue passed", flush=True)
    fits(320)
    find("#menu").click()
    find("#account [data-act=logout]").click()
    find("#signin").wait_for()
    assert not errors, errors
    print("Mobile navigation, schedule, audit and logout passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sk06-") as directory:
        verify(directory, cached=args.cached, dashboard_check=check_dashboard)
    print("SK-06 acceptance checks passed")
