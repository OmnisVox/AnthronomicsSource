"""Verify the original canvas and its controls on the Garden homepage."""
import os
from playwright.sync_api import sync_playwright, expect
from public_preview import Preview

fixture = Preview()
try:
    fixture.setUp()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM'), args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':390, 'height':844}, reduced_motion='no-preference')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(fixture.base + '/')
        page.get_by_role('link', name='Watch the original animation', exact=False).click()
        frame = page.frame_locator('#original-visual-frame')
        canvas = frame.locator('#world')
        expect(canvas).to_be_visible()
        assert frame.locator('body').evaluate('(el)=>getComputedStyle(el).backgroundColor') == 'rgb(250, 249, 245)'
        assert frame.locator('.standalone-banner').is_hidden()
        assert frame.locator('body').evaluate('(el)=>el.scrollWidth <= innerWidth')
        assert page.locator('#original-visual-frame').evaluate('(el)=>Math.abs(el.clientHeight - el.contentDocument.body.getBoundingClientRect().height)<3')
        before = canvas.evaluate('(el)=>el.toDataURL()')
        frame.get_by_role('button', name='Run', exact=False).first.click()
        expect(frame.locator('#status')).to_have_text('Running')
        frame.locator('#supplyBtn').click()
        expect(frame.locator('#log')).to_contain_text('Supply shock')
        frame.locator('#pauseBtn').click()
        expect(frame.locator('#status')).to_have_text('Paused')
        assert canvas.evaluate('(el)=>el.toDataURL()') != before
        frame.locator('#fastBtn').click()
        expect(frame.locator('#report')).to_be_visible()
        assert not errors, errors
        page.goto(fixture.base + '/visual.html')
        assert 'garden-embed' not in (page.locator('html').get_attribute('class') or '')
        expect(page.locator('.standalone-banner')).to_be_visible()
        print('Original canvas changes, shock/pause/end controls work, light mobile embed fits, direct demo preserved.')
finally:
    fixture.doCleanups()
