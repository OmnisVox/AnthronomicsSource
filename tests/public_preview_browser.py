"""Run real browser smoke on the local app; ANTH_PREVIEW_URL uses the deployed page."""
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from public_preview import Preview

fixture=None
try:
    url=os.getenv('ANTH_PREVIEW_URL')
    if not url:
        fixture=Preview()
        fixture.setUp()
        url=fixture.base
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':390,'height':844},accept_downloads=True)
        errors=[]; page.on('pageerror',lambda err: errors.append(str(err)))
        page.goto(url+'/',wait_until='domcontentloaded')
        expect(page.locator('#live-setup')).to_be_visible()
        assert page.url.rstrip('/')==url.rstrip('/')
        assert page.locator('body').evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(250, 249, 245)'
        run=page.get_by_role('button',name='Run simulation',exact=True)
        expect(run).to_be_enabled(timeout=15000)
        box=run.bounding_box()
        assert box and box['y']+box['height']<=page.viewport_size['height']
        expect(page.get_by_role('heading',name='Run an economy')).to_be_visible()
        assert 'ANTH-WORK-001' not in page.locator('body').inner_text()
        expect(page.get_by_role('heading',name='Recorded finance laboratory')).to_have_count(0)
        page.get_by_role('link',name='About',exact=True).click()
        page.wait_for_url('**/about.html')
        expect(page.get_by_role('heading',name='About the Anthronomics model')).to_be_visible()
        expect(page.get_by_role('heading',name='Recorded finance laboratory')).to_be_visible()
        expect(page.locator('a[href*="visual.html"]')).to_have_count(0)
        v810=page.request.get(url+'/v810.html')
        assert v810.ok and 'href="visual.html"' not in v810.text()
        page.get_by_role('link',name='Back to the simulator').click()
        page.wait_for_url(url+'/')
        expect(run).to_be_enabled(timeout=15000)
        page.get_by_label('Economic rules',exact=True).select_option('hybrid')
        page.get_by_label('Population',exact=True).fill('10')
        page.get_by_label('Days',exact=True).fill('3')
        page.locator('#live-advanced summary').click()
        page.get_by_label('Random seed',exact=True).fill('907')
        page.get_by_label('Target labor replaced by automation (%)',exact=True).fill('50')
        page.get_by_label('Initial material reserve',exact=True).fill('42')
        run.click()
        expect(page.get_by_text('New run · 10 people · 3 days · seed 907.')).to_be_visible(timeout=30000)
        expect(page.locator('#live-progress')).to_have_attribute('value','100')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        with page.expect_download() as downloaded:page.get_by_role('button',name='Download result JSON').click()
        report=json.loads(Path(downloaded.value.path()).read_text())
        assert report['config']['regime']=='hybrid' and report['config']['automation']==.5
        assert report['config']['overrides']['config.resource_start']==42 and len(report['daily'])==3
        assert report['config']['overrides']['transition.end_day']==1 and report['daily'][-1]['automation_level']==.5
        expect(page.get_by_role('heading',name='Essential orders filled')).to_be_visible()
        expect(page.get_by_role('img',name='Daily employment hours',exact=False)).to_be_visible()
        visual=page.get_by_role('region',name='Visual Economy')
        expect(visual.get_by_role('heading',name='Visual Economy')).to_be_visible()
        expect(visual.locator('.visual-cards strong').nth(0)).to_have_text(str(report['replay']['days'][0]['fulfilled_essential_orders']).removesuffix('.0'))
        expect(visual.locator('.visual-cards strong').nth(1)).to_have_text(str(len(report['replay']['days'][0]['shortfall_agents']))+' of 10')
        assert sum(int(v) for v in visual.locator('.visual-flows dd').all_text_contents())==10
        visual.get_by_role('slider',name='Visualization day').fill('3')
        expect(visual.locator('.visual-clock')).to_contain_text('Day 3 of 3')
        expect(visual.locator('.visual-cards strong').nth(3)).to_have_text('50%')
        assert visual.evaluate('(e)=>getComputedStyle(e).backgroundColor')=='rgb(250, 249, 245)'
        visual.get_by_role('button',name='Play visualization').click()
        expect(visual.get_by_role('button',name='Pause visualization')).to_be_visible()
        visual.get_by_role('button',name='Pause visualization').click()
        visual.get_by_text('Open the detailed town map').click()
        expect(page.get_by_role('heading',name='Replay your town')).to_be_visible()
        expect(page.get_by_text('Through day 1:',exact=False)).to_be_visible()
        first=page.locator('.replay-agent').first
        before=first.evaluate('(e)=>e.style.transform')
        page.get_by_role('slider',name='Replay day').fill('3')
        expect(page.get_by_text('Through day 3:',exact=False)).to_be_visible()
        expect(page.get_by_text('Day 3 of 3',exact=True)).to_be_visible()
        assert first.evaluate('(e)=>e.style.transform')!=before
        page.get_by_role('button',name='Play replay').click()
        expect(page.get_by_role('button',name='Pause replay')).to_be_visible()
        expect(page.get_by_text('Day 1 of 3',exact=True)).to_be_visible()
        page.get_by_role('button',name='Pause replay').click()
        expect(page.get_by_role('button',name='Play replay')).to_be_visible()
        assert len(report['replay']['days'])==3
        page.get_by_role('link',name='Play this run in the original animation').click()
        original=page.frame_locator('#original-visual-frame')
        expect(original.locator('#status')).to_have_text('Research run ready')
        expect(original.locator('#supplyBtn')).to_be_hidden()
        expect(original.locator('#world')).to_be_visible()
        expect(original.locator('#day')).to_have_text('1 / 3')
        expected=report['replay']['days'][0]['visual']['resources']
        assert expected is not None
        expect(original.locator('#resources')).to_have_text(original.locator('body').evaluate('(el, v)=>new Intl.NumberFormat(undefined,{maximumFractionDigits:1}).format(v)',expected))
        eco=report['replay']['days'][0]['visual']['ecology']
        assert 0 <= eco <= 100
        expect(original.locator('#eco')).to_have_text(original.locator('body').evaluate('(el, v)=>new Intl.NumberFormat(undefined,{maximumFractionDigits:1}).format(v)',eco))
        original.get_by_role('slider',name='Research replay day').fill('3')
        expect(original.locator('#day')).to_have_text('3 / 3')
        original.get_by_role('button',name='Play research run').click()
        expect(original.locator('#status')).to_have_text('Playing research run')
        expect(original.locator('#day')).to_have_text('1 / 3')
        original.get_by_role('button',name='Pause',exact=False).click()
        expect(original.locator('#status')).to_have_text('Research replay paused')
        assert not errors,errors
        print('Browser verified inline mobile run, light theme, results, replay controls, and JSON export.')
finally:
    if fixture:fixture.doCleanups()
