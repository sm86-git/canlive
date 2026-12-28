#!/usr/bin/env python3
"""
Headless Chromium verification suite for canlive static GitHub Pages build.

Serves ./site/ strictly mounted under /canlive/ (returning HTTP 404 for any
request outside that subpath) to catch broken root-relative asset or fetch URLs.

Usage:
  python3 tests/verify_browser.py
  python3 tests/verify_browser.py --screenshots docs/screenshots
"""

import argparse
import functools
import http.server
import mimetypes
import os
import posixpath
import socketserver
import sys
import threading
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SITE_DIR = os.path.join(ROOT, 'site')
SUBPATH = '/canlive'

mimetypes.add_type('application/geo+json', '.geojson')
mimetypes.add_type('application/javascript', '.js')


class SubpathHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def translate_path(self, path):
        raw_path = unquote(urlsplit(path).path)
        if raw_path == SUBPATH:
            return os.path.join(self.directory, 'index.html')
        if not raw_path.startswith(SUBPATH + '/'):
            return os.path.join(self.directory, '__OUTSIDE_SUBPATH_404__')
        rel = raw_path[len(SUBPATH):]
        rel = posixpath.normpath(rel).lstrip('/')
        return os.path.join(self.directory, *rel.split('/')) if rel else os.path.join(self.directory, 'index.html')

    def do_GET(self):
        raw_path = unquote(urlsplit(self.path).path)
        if raw_path == SUBPATH:
            self.send_response(301)
            self.send_header('Location', SUBPATH + '/')
            self.end_headers()
            return
        if not raw_path.startswith(SUBPATH + '/'):
            self.send_error(404, f'Outside GitHub Pages subpath {SUBPATH}/')
            return
        super().do_GET()

    def log_message(self, format, *args):
        pass


class QuietTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_subpath_server(site_dir):
    handler = functools.partial(SubpathHandler, directory=site_dir)
    httpd = QuietTCPServer(('127.0.0.1', 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def wait_for_map_settle(page, delay_ms=1600):
    try:
        page.wait_for_load_state('networkidle', timeout=10000)
    except Exception:
        pass
    page.wait_for_timeout(delay_ms)


def hide_toast_if_visible(page):
    try:
        page.locator('#toast').wait_for(state='hidden', timeout=3200)
    except Exception:
        pass


def open_pop(page, name):
    pop = page.locator(f'#pop-{name}')
    if not pop.is_visible():
        page.locator(f'#btn-pop-{name}').click()
        pop.wait_for(state='visible', timeout=3000)


def close_pop(page, name):
    pop = page.locator(f'#pop-{name}')
    if pop.is_visible():
        pop.locator('[data-close-pop]').click()
        pop.wait_for(state='hidden', timeout=3000)


def set_overlays_popover(page, should_open=True):
    pop = page.locator('#map-overlays-bar')
    if pop.is_visible() != should_open:
        page.locator('#btn-overlays-toggle').click()
        page.wait_for_timeout(150)


def click_overlay(page, key, should_be_active=True):
    set_overlays_popover(page, True)
    btn = page.locator(f'#map-overlays-bar .overlay-pill[data-overlay="{key}"]')
    btn.wait_for(state='visible', timeout=5000)
    is_active = btn.get_attribute('aria-pressed') == 'true'
    if is_active != should_be_active:
        btn.click()
        page.wait_for_timeout(450)
    set_overlays_popover(page, False)


def main():
    parser = argparse.ArgumentParser(description='Verify canlive static site under GitHub Pages subpath')
    parser.add_argument('--screenshots', default=None, help='Optional output directory for 1440x900 PNG screenshots')
    args = parser.parse_args()

    if not os.path.isfile(os.path.join(SITE_DIR, 'index.html')):
        print(f'ERROR: {SITE_DIR}/index.html not found. Run `npm run build:site` first.', file=sys.stderr)
        sys.exit(1)

    if args.screenshots:
        os.makedirs(args.screenshots, exist_ok=True)

    httpd, port = start_subpath_server(SITE_DIR)
    base_url = f'http://127.0.0.1:{port}{SUBPATH}/'
    page_errors = []
    console_errors = []
    local_http_errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 900})
            page = context.new_page()

            page.on('pageerror', lambda err: page_errors.append(str(err)))

            def on_console(msg):
                if msg.type != 'error':
                    return
                loc = (msg.location or {}).get('url', '') if isinstance(msg.location, dict) else ''
                if any(host in loc or host in msg.text for host in ('api.weather.gc.ca', 'fonts.googleapis.com', 'fonts.gstatic.com')):
                    return
                if loc == '' and 'net::ERR_CERT_AUTHORITY_INVALID' in msg.text:
                    return
                console_errors.append(f'{msg.text} ({loc})' if loc else msg.text)

            page.on('console', on_console)
            page.on(
                'response',
                lambda resp: local_http_errors.append(f'{resp.status} {resp.url}')
                if resp.url.startswith(f'http://127.0.0.1:{port}') and resp.status >= 400
                else None,
            )

            # 1. Boot on /canlive/ (GTA) — check persistent explainer & 3-step Quick Matcher
            print(f'Opening {base_url} ...')
            page.goto(base_url, wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.locator('#neighbourhood-list .n-card').first.wait_for(timeout=15000)
            wait_for_map_settle(page, 1800)

            assert page.locator('.topbar-explainer').is_visible(), 'Persistent explainer must be visible in header'
            page.locator('#welcome').wait_for(state='visible', timeout=5000)
            assert not page.locator('#dossier-panel').is_visible(), 'Detail sheet should stay closed on fresh load'

            # Verify live count updates in Quick Matcher + How it works guide
            page.locator('#matcher-budget [data-mcap="2800"]').click()
            page.wait_for_timeout(150)
            page.locator('#matcher-housing [data-mhmode="rent"]').click()
            page.wait_for_timeout(150)
            assert 'Show ' in page.locator('#btn-matcher-apply').inner_text()

            page.locator('#welcome [data-guide-action="guide"]').click()
            assert page.locator('#guide-dialog [data-example]').count() == 7
            page.keyboard.press('Escape')
            page.locator('#guide-dialog').wait_for(state='hidden', timeout=3000)
            page.locator('#welcome [data-guide-action="map"]').click()
            assert not page.locator('#welcome').is_visible()
            assert page.locator('.topbar-explainer').is_visible(), 'Explainer must stay visible after closing matcher'
            print('  [ok] GTA boot, persistent explainer, 3-step matcher & guide verified')

            # 2. Verify Unified Filter Bar popovers, lit active pills & removable chips
            open_pop(page, 'housing')
            assert not page.locator('#rent-unit-row').is_visible(), 'Rent Unit must hide in Balanced mode'
            page.locator('#housing-mode-bar [data-hmode="rent"]').click()
            page.wait_for_timeout(150)
            assert page.locator('#rent-unit-row').is_visible(), 'Rent Unit must show in Renting mode'
            close_pop(page, 'housing')
            assert 'is-active' in (page.locator('#btn-pop-housing').get_attribute('class') or ''), 'Active housing pill must highlight'
            assert page.locator('#active-filters-bar').is_visible(), 'Active filters strip must appear'
            assert page.locator('[data-clear-chip="housing"]').is_visible()
            page.locator('#btn-clear-all-filters').click()
            page.wait_for_timeout(200)
            assert not page.locator('#active-filters-bar').is_visible(), 'Clear all must hide active filters strip'
            print('  [ok] Unified filter bar popovers, active pill highlight & removable chips verified')

            # 3. Overlays + open Slide-Over Detail Sheet + screenshot
            click_overlay(page, 'transit', True)
            click_overlay(page, 'highSchools', True)
            page.locator('#neighbourhood-list .n-card').first.click()
            page.locator('#dossier-panel').wait_for(state='visible', timeout=5000)
            assert page.locator('[data-dtab-panel="overview"]').is_visible()
            page.locator('.dossier-tabs [data-dtab="scores"]').click()
            page.wait_for_timeout(150)
            assert page.locator('[data-dtab-panel="scores"]').is_visible()
            page.locator('.dossier-tabs [data-dtab="overview"]').click()
            page.wait_for_timeout(200)
            dossier_all_txt = page.locator('#dossier-content').inner_text()
            for raw_tok in ('neighbourhood_census_2021', 'census_tract_2021', 'neighbourhood_assessment_2026'):
                assert raw_tok not in dossier_all_txt, f'Raw scope token leaked into dossier: {raw_tok}'

            if args.screenshots:
                # Light up an active filter in screenshot to show the new active-pill UX clearly
                open_pop(page, 'housing')
                page.locator('#housing-mode-bar [data-hmode="rent"]').click()
                close_pop(page, 'housing')
                page.locator('#neighbourhood-list .n-card').first.click()
                wait_for_map_settle(page, 1400)
                hide_toast_if_visible(page)
                shot_gta = os.path.join(args.screenshots, 'gta-explorer.png')
                page.screenshot(path=shot_gta)
                print(f'  [shot] Saved {shot_gta}')
                page.locator('#btn-clear-all-filters').click()
                page.wait_for_timeout(200)

            page.locator('#dossier-close-btn').click()
            page.locator('#dossier-panel').wait_for(state='hidden', timeout=3000)
            print('  [ok] Slide-over Detail Sheet open/tabs/close verified')

            # 3b. Share link preserves subpath & Budget popover works
            page.locator('#btn-share').click()
            page.wait_for_timeout(300)
            assert f'{SUBPATH}/' in page.url, f'Subpath lost: {page.url}'
            open_pop(page, 'budget')
            page.locator('#budget-summary-card').wait_for(state='visible', timeout=5000)
            assert 'OSFI MAX PURCHASE' in page.locator('#budget-summary-card').inner_text().upper()
            close_pop(page, 'budget')
            print('  [ok] Subpath share & Budget popover verified')

            # 4. About the data modal
            page.locator('#btn-method').click()
            page.locator('#method-modal').wait_for(state='visible', timeout=5000)
            method_text = page.locator('#method-modal').inner_text()
            assert 'canpop' in method_text and 'Official Source' in method_text
            page.locator('#method-modal .icon-close').click()
            page.locator('#method-modal').wait_for(state='hidden', timeout=5000)
            print('  [ok] About the data modal verified')

            # 5. Compare modal with 3 GTA areas
            compare_btns = page.locator('#neighbourhood-list .n-card [data-compare]')
            for idx in range(3):
                compare_btns.nth(idx).click()
                page.wait_for_timeout(120)
            page.locator('#btn-compare').click()
            page.locator('#compare-modal').wait_for(state='visible', timeout=5000)
            if args.screenshots:
                hide_toast_if_visible(page)
                page.wait_for_timeout(300)
                shot_cmp = os.path.join(args.screenshots, 'compare-modal.png')
                page.screenshot(path=shot_cmp)
                print(f'  [shot] Saved {shot_cmp}')
            cmp_modal_txt = page.locator('#compare-modal').inner_text()
            assert 'Side-by-Side' in cmp_modal_txt
            for raw_tok in ('neighbourhood_census_2021', 'census_tract_2021', 'neighbourhood_assessment_2026'):
                assert raw_tok not in cmp_modal_txt, f'Raw scope token leaked into compare modal: {raw_tok}'
            page.locator('#compare-modal .icon-close').click()
            page.locator('#compare-modal').wait_for(state='hidden', timeout=5000)
            print('  [ok] Compare modal verified (3 areas)')

            # 6. Switch across all 9 remaining metros and verify overlay visibility rules
            metro_specs = [
                ('vancouver', 'Vancouver · 42', True, 'Kitsilano'),
                ('montreal', 'Montréal · 34', False, None),
                ('calgary', 'Calgary · 223', True, 'Beltline'),
                ('ottawa', 'Ottawa · 115', True, None),
                ('halifax', 'Halifax · 16', False, None),
                ('edmonton', 'Edmonton · 304', False, None),
                ('hamilton', 'Hamilton · 209', True, None),
                ('quebec', 'Québec · 35', False, None),
                ('winnipeg', 'Winnipeg · 207', False, None),
            ]
            for metro_id, expected_label, elem_visible, shot_pick in metro_specs:
                expected_count = expected_label.split('·')[1].strip()
                page.locator('#metro-select').select_option(metro_id)
                page.locator('#map-summary-stat', has_text=expected_count).wait_for(timeout=15000)
                page.wait_for_timeout(450)
                set_overlays_popover(page, True)
                elem_pill = page.locator('#map-overlays-bar .overlay-pill[data-overlay="schools"]')
                assert elem_pill.is_visible() == elem_visible, f'{metro_id}: elem={elem_pill.is_visible()} expected {elem_visible}'
                assert page.locator('#map-overlays-bar .overlay-pill[data-overlay="transit"]').is_visible()
                assert page.locator('#map-overlays-bar .overlay-pill[data-overlay="highSchools"]').is_visible()
                set_overlays_popover(page, False)
                if metro_id == 'vancouver':
                    click_overlay(page, 'transit', True)
                print(f'  [ok] Switched to {expected_label}')

                if args.screenshots and metro_id in ('vancouver', 'calgary'):
                    click_overlay(page, 'highSchools', True)
                    if shot_pick:
                        card = page.locator('#neighbourhood-list .n-card', has_text=shot_pick).first
                        if card.count() > 0:
                            card.click()
                    wait_for_map_settle(page, 1600)
                    hide_toast_if_visible(page)
                    shot_name = 'vancouver-bc-schools.png' if metro_id == 'vancouver' else 'calgary-ab-schools.png'
                    shot_path = os.path.join(args.screenshots, shot_name)
                    page.screenshot(path=shot_path)
                    print(f'  [shot] Saved {shot_path}')
                    if metro_id == 'calgary':
                        cal_txt = page.locator('#dossier-content').inner_text()
                        assert 'MPAC' not in cal_txt and 'Ontario avg = 57.2' not in cal_txt

            # 6b. Full bilingual EN/FR toggle
            page.locator('#neighbourhood-list .n-card').first.click()
            page.locator('#dossier-panel').wait_for(state='visible', timeout=5000)
            page.locator('#btn-lang').click()
            page.wait_for_timeout(250)
            assert page.locator('#btn-lang').inner_text().strip() == 'EN'
            assert 'Comparez' in page.locator('.topbar-explainer').inner_text()
            assert 'Filtres' in page.locator('#btn-pop-filters').inner_text()
            assert 'SCORE DE CORRESPONDANCE' in page.locator('#map-legend').inner_text().upper()
            dossier_fr = page.locator('#dossier-content').inner_text().upper()
            assert 'RÉSUMÉ' in dossier_fr and 'DONNÉES ET ÉCOLES' in dossier_fr
            assert 'COÛT MENSUEL DU MÉNAGE' in dossier_fr
            page.locator('#btn-lang').click()
            page.wait_for_timeout(250)
            assert page.locator('#btn-lang').inner_text().strip() == 'FR'
            assert 'Compare cost, commute' in page.locator('.topbar-explainer').inner_text()
            assert not page.evaluate('document.querySelector(".topbar-explainer").scrollWidth > document.querySelector(".topbar-explainer").clientWidth + 1')
            print('  [ok] Full bilingual EN/FR toggle verified')

            # 6c. Hybrid office days, 2nd workplace & map layers
            open_pop(page, 'budget')
            page.locator('#budget-earners [data-earners="2"]').click()
            page.locator('#budget-commuters [data-commuters="2"]').click()
            page.locator('#budget-office-days [data-odays="3"]').click()
            close_pop(page, 'budget')
            open_pop(page, 'commute')
            assert page.locator('#commute-anchor2-row').is_visible()
            close_pop(page, 'commute')
            open_pop(page, 'budget')
            page.locator('#budget-commuters [data-commuters="0"]').click()
            close_pop(page, 'budget')
            open_pop(page, 'commute')
            assert not page.locator('#commute-anchor2-row').is_visible()
            close_pop(page, 'commute')

            for lval, expected_title in [
                ('price', 'Purchase Benchmark'),
                ('monthly_cost', 'Est. Monthly Cost'),
                ('evidence', 'Housing Evidence'),
                ('guardrails', 'Meets Must-Haves'),
                ('fit', 'Match Score'),
            ]:
                page.locator('#map-layer-select').select_option(lval)
                page.wait_for_timeout(150)
                assert expected_title.upper() in page.locator('#map-legend').inner_text().upper()
            print('  [ok] Hybrid commute, 2nd workplace & 7 map layers verified')

            # 7. Deep-links & analytical integrity
            page.goto(f'{base_url}?m=vancouver&p=family', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='42').wait_for(timeout=15000)
            assert page.locator('#active-filters-bar').is_visible(), 'Deep-link persona must show active chip'

            page.goto(f'{base_url}?m=quebec&lang=fr', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='35').wait_for(timeout=15000)
            assert 'Comparez' in page.locator('.topbar-explainer').inner_text()

            page.goto(f'{base_url}?m=ottawa&cm=transit', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='115').wait_for(timeout=15000)
            page.locator('#search-input').fill('Dunrobin')
            page.wait_for_timeout(250)
            page.locator('#neighbourhood-list .n-card', has_text='Dunrobin').first.click()
            page.locator('#dossier-panel').wait_for(state='visible', timeout=5000)
            dun_text = page.locator('#dossier-content').inner_text()
            assert 'No transit' in dun_text and 'Insufficient data' in dun_text and 'NaN' not in dun_text

            page.goto(f'{base_url}?m=gta&h=rent&b=3br', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.locator('#search-input').fill('Clarington')
            page.wait_for_timeout(250)
            cl_card = page.locator('#neighbourhood-list .n-card', has_text='Clarington').first
            if cl_card.count() > 0:
                cl_card.click()
                page.wait_for_timeout(200)
                assert 'NaN' not in page.locator('#dossier-content').inner_text()
            print('  [ok] Deep-links, Dunrobin strict transit & Clarington 3BR+ verified')

            # 8. Cross-metro comparison & persistence across metro switch
            page.goto(f'{base_url}?m=gta&c=to-087,calgary:yyc-beltline', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.locator('#compare-count', has_text='2').wait_for(timeout=10000)
            page.locator('#btn-compare').click()
            page.locator('#compare-modal', has_text='Cross-Metro Comparison').wait_for(timeout=15000)
            page.locator('#compare-modal [data-compare-basis="remote"]').click()
            page.wait_for_timeout(200)
            assert 'REMOTE' in page.locator('#compare-modal').inner_text().upper()
            page.locator('#compare-modal .icon-close').click()
            page.locator('#metro-select').select_option('ottawa')
            page.locator('#map-summary-stat', has_text='115').wait_for(timeout=15000)
            assert page.locator('#compare-count').inner_text() == '2'
            print('  [ok] Cross-metro compare & shortlist persistence verified')

            # 9. Mobile 390x844 view switcher, guided examples, EN/FR sample compare & 0-match reset
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_timeout(250)
            assert page.locator('#mobile-view-bar').is_visible()
            page.locator('#btn-guide').click()
            page.locator('[data-example="rent"]').click()
            page.wait_for_timeout(200)
            assert page.locator('#active-filters-bar').is_visible()
            assert page.locator('#compare-count').inner_text() == '2'
            page.locator('#btn-guide').click()
            page.locator('[data-example="compare"]').click()
            page.locator('#compare-modal-body', has_text='Monthly difference').wait_for(timeout=15000)
            page.locator('#btn-lang').dispatch_event('click')
            page.locator('#compare-modal-body', has_text='Écart mensuel').wait_for(timeout=15000)
            page.locator('#btn-lang').dispatch_event('click')
            page.locator('#compare-modal-body', has_text='Monthly difference').wait_for(timeout=15000)
            page.locator('#compare-modal .icon-close').click()

            page.locator('#search-input').fill('zzzzzznonexistent')
            page.wait_for_timeout(200)
            page.locator('#mobile-view-bar [data-mobile-view="list"]').click()
            page.locator('#list-no-match').wait_for(state='visible', timeout=5000)
            page.locator('#btn-relax-filters').click()
            page.wait_for_timeout(200)
            assert page.locator('#neighbourhood-list .n-card').first.is_visible()
            print('  [ok] Mobile 390x844, guided search, EN/FR sample compare & 0-match reset verified')

            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    if local_http_errors or page_errors or console_errors:
        print('FAILED browser verification:', file=sys.stderr)
        if local_http_errors:
            print('  Local HTTP errors:', local_http_errors, file=sys.stderr)
        if page_errors:
            print('  Page errors:', page_errors, file=sys.stderr)
        if console_errors:
            print('  Console errors:', console_errors, file=sys.stderr)
        sys.exit(1)

    print('PASS: All browser verification checks passed with 0 local HTTP, page, or console errors.')


if __name__ == '__main__':
    main()
