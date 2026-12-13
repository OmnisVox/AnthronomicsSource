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
        run=page.get_by_role('button',name='Run simulation',exact=True)
        animation=page.get_by_role('heading',name='Original economy animation')
        settings=page.get_by_role('heading',name='1. Set up your town')
        expect(animation).to_be_visible()
        assert run.bounding_box()['y'] < animation.bounding_box()['y'] < page.viewport_size['height']
        assert animation.bounding_box()['y'] < settings.bounding_box()['y']
        page.get_by_role('link',name='Adjust simulation settings').click()
        expect(settings).to_be_in_viewport()
        population=page.get_by_role('button',name='About Population',exact=True)
        explanation=page.locator('#live-population-hint-panel')
        expect(explanation).to_be_hidden()
        population.hover()
        expect(explanation).to_be_visible()
        expect(explanation).to_contain_text('10–60')
        page.keyboard.press('Escape')
        expect(explanation).to_be_hidden()
        population.focus()
        page.keyboard.press('Enter')
        expect(explanation).to_be_visible()
        page.keyboard.press('Escape')
        expect(explanation).to_be_hidden()
        page.locator('#live-population').focus()
        page.keyboard.press('Shift+Tab')
        expect(population).to_be_focused()
        expect(explanation).to_be_visible()
        page.keyboard.press('Escape')
        touch=browser.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True)
        touch.goto(fixture.base+'/')
        trigger=touch.get_by_role('button',name='About Population',exact=True)
        tip=touch.locator('#live-population-hint-panel')
        trigger.tap()
        expect(tip).to_be_visible()
        trigger.tap()
        expect(tip).to_be_hidden()
        touch.close()
        page.locator('#original-animation').scroll_into_view_if_needed()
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
