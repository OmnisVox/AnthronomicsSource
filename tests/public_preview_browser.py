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
        page.get_by_role('link',name='Run a live simulation').click()
        page.wait_for_url('**/live.html')
        run=page.get_by_role('button',name='Run simulation',exact=True)
        expect(run).to_be_enabled(timeout=15000)
        page.get_by_label('Economic regime').select_option('hybrid')
        page.get_by_label('Population').fill('10')
        page.get_by_label('Days',exact=True).fill('3')
        page.get_by_label('Random seed').fill('907')
        page.get_by_label('External automation').fill('0.5')
        page.get_by_label('Initial material reserve').fill('42')
        run.click()
        expect(page.get_by_text('New run · 10 people · 3 days · seed 907.')).to_be_visible(timeout=30000)
        expect(page.locator('#progress')).to_have_attribute('value','100')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        with page.expect_download() as downloaded:page.get_by_role('button',name='Download result JSON').click()
        report=json.loads(Path(downloaded.value.path()).read_text())
        assert report['config']['regime']=='hybrid' and report['config']['automation']==.5
        assert report['config']['overrides']['config.resource_start']==42 and len(report['daily'])==3
        assert not errors,errors
        print('Browser verified mobile layout, guest submission, real run, results and JSON export.')
finally:
    if fixture:fixture.doCleanups()
