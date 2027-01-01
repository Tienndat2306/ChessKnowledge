// Run with a local Playwright installation and Chrome against the private trial.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const study=require("../../evaluations/ky_release/sk069n.json");
const roster=[["linh","fox","Cô"],["ma","horse","Thầy"],["huyen","dragon","Thầy"],["ky","turtle","Thầy"]];
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true,args:["--disable-background-networking","--no-proxy-server"]});
 try {
  for(const width of [390,1440]){
   const page=await browser.newPage({viewport:{width,height:width===390?844:960}});
   const errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route("**/*",r=>new URL(r.request().url()).hostname==="ky.localhost"?r.continue():r.abort());
   for(const [slug,portrait,speaker] of roster){
    await page.goto("http://ky.localhost:8081/#academy");
    const card=page.locator('.mentorCard[data-piece="'+portrait+'"]');
    await card.press('Enter');
    await page.locator('dialog a[href="#academy/'+slug+'"]').press('Enter');
    await page.locator('.linhStart button').filter({hasText:/Ollama/}).click({timeout:30000});
    console.log(width,slug,await page.locator('.linhBio h1').textContent());
    const input=page.locator(".linhComposer textarea");
    const vi=width===390;
    await input.fill(vi?speaker+" cho em hỏi sau khi hậu ăn quân trong Lichess 003cs thì cần tính tiếp đòn phản công nào?":
       "Explain the skewer when the king is in front of the queen.");
    const response=page.waitForResponse(r=>r.url().endsWith("/sessions/preview"),{timeout:65000});
    await input.press("Enter");
    const res=await response;
    assert.equal(res.request().postDataJSON().mentor,(slug==='linh'?'co_':'sensei_')+slug);
    const answer=await res.json();
    console.log(res.status(),answer.source,answer.reply?.slice(0,110));
    assert.equal(answer.source,'ollama');
    assert.equal(answer.citations?.length,1);
    const ref=answer.citations[0];
    assert.equal(ref.chunk_id,vi?"lichess.puzzle.3030336373.vi.r4.c01":"chess.wiki.skewer.en.r1.c01");
    assert.equal(ref.release_id,study.release);
    for(const term of vi?[speaker,"Qxe5","Rc1+","Kf2"]:["exposes the queen"])assert.ok(answer.reply.includes(term),term);
    await page.locator(".kyCitation summary").press("Enter");
    const credit=page.locator(".kyCitation[open] > p");
    await credit.waitFor();
    assert.equal(await credit.textContent(),ref.attribution);
    assert.equal(await page.locator(".kyBoard [data-square]").count(),64);
    await page.locator(".kyControls button").last().press('Enter');
    await page.waitForFunction(()=>document.querySelector(".kyControls span")?.textContent.startsWith("1/"));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    assert.deepEqual(errors,[]);
    console.log(width,slug,ref.chunk_id,"credit, keyboard, layout and board verified");
   }
   await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
