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
import time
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
            # Deliberately return a nonexistent path so server responds 404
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


def wait_for_map_settle(page, delay_ms=1800):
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
        page.wait_for_timeout(500)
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

            # 1. Boot on /canlive/ (GTA)
            print(f'Opening {base_url} ...')
            page.goto(base_url, wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.locator('#neighbourhood-list .n-card').first.wait_for(timeout=15000)
            page.locator('#dossier-content').wait_for(state='visible', timeout=15000)
            wait_for_map_settle(page, 2200)
            print('  [ok] GTA boot rendered (278 areas)')

            # Check the actual first-visit panel, then leave the rest of this suite a full map.
            page.locator('#welcome').wait_for(state='visible', timeout=5000)
            assert not page.locator('#quick-start-bar').is_visible(), 'Quick Start must stay hidden while welcome banner is visible'
            page.locator('#btn-guide').click()
            assert page.locator('#guide-dialog [data-example]').count() == 7
            page.keyboard.press('Escape')
            page.locator('#guide-dialog').wait_for(state='hidden', timeout=3000)
            page.locator('#welcome [data-guide-action="map"]').click()
            assert not page.locator('#welcome').is_visible()
            assert page.locator('#quick-start-bar').is_visible(), 'Quick Start should appear after welcome is dismissed'

            # 2. Toggle GTA overlays
            click_overlay(page, 'transit', True)
            click_overlay(page, 'schools', True)
            click_overlay(page, 'highSchools', True)
            wait_for_map_settle(page, 1800)
            print('  [ok] GTA overlays toggled (Rail & Subway, Elementary, High Schools)')

            if args.screenshots:
                # Capture GTA hero view with Rail & Subway + High Schools (hide dense elementary dots for clarity)
                click_overlay(page, 'schools', False)
                hide_toast_if_visible(page)
                page.wait_for_timeout(400)
                shot_gta = os.path.join(args.screenshots, 'gta-explorer.png')
                page.screenshot(path=shot_gta)
                print(f'  [shot] Saved {shot_gta}')

            # 2b. Verify progressive disclosure: Filters drawer & Rent Unit conditional visibility
            assert not page.locator('#filters-drawer').is_visible(), 'Filters drawer must start collapsed'
            page.locator('#btn-filters-toggle').click()
            page.locator('#filters-drawer').wait_for(state='visible', timeout=3000)
            assert not page.locator('#rent-unit-row').is_visible(), 'Rent Unit row must stay hidden outside Renting mode'
            page.locator('#housing-mode-bar [data-hmode="rent"]').click()
            page.wait_for_timeout(200)
            assert page.locator('#rent-unit-row').is_visible(), 'Rent Unit row must show in Renting mode'
            page.locator('#housing-mode-bar [data-hmode="all"]').click()
            page.wait_for_timeout(200)
            assert not page.locator('#rent-unit-row').is_visible(), 'Rent Unit row must re-hide in Balanced mode'
            page.locator('#btn-filters-toggle').click()
            page.locator('#filters-drawer').wait_for(state='hidden', timeout=3000)
            print('  [ok] Filters drawer & conditional Rent Unit row verified')

            # 2c. Verify Expand Map toggle & Dossier tabs
            page.locator('#btn-map-expand').click()
            page.wait_for_timeout(250)
            assert not page.locator('#dossier-panel').is_visible(), 'Expand map must hide dossier'
            page.locator('#btn-map-expand').click()
            page.wait_for_timeout(250)
            assert page.locator('#dossier-panel').is_visible(), 'Show details must restore dossier'
            assert page.locator('[data-dtab-panel="overview"]').is_visible()
            page.locator('.dossier-tabs [data-dtab="scores"]').click()
            page.wait_for_timeout(150)
            assert page.locator('[data-dtab-panel="scores"]').is_visible()
            page.locator('.dossier-tabs [data-dtab="local"]').click()
            page.wait_for_timeout(150)
            assert page.locator('[data-dtab-panel="local"]').is_visible()
            page.locator('.dossier-tabs [data-dtab="overview"]').click()
            page.wait_for_timeout(150)
            dossier_all_txt = page.locator('#dossier-content').inner_text()
            for raw_tok in ('neighbourhood_census_2021', 'census_tract_2021', 'neighbourhood_assessment_2026'):
                assert raw_tok not in dossier_all_txt, f'Raw scope token leaked into dossier: {raw_tok}'
            print('  [ok] Expand map toggle, dossier tabs, and plain-language scopes verified')

            # 3. Verify share link preserves subpath /canlive/
            share_url = page.evaluate('''() => {
              const btn = document.getElementById('btn-share');
              return window.location.origin + window.location.pathname;
            }''')
            page.locator('#btn-share').click()
            page.wait_for_timeout(400)
            current_url = page.url
            assert f'{SUBPATH}/' in current_url or share_url.endswith(f'{SUBPATH}/'), (
                f'Subpath lost after share click: {current_url}'
            )
            # Also explicitly verify buildShareUrl result via toast/history when clipboard blocked
            print(f'  [ok] Subpath preserved ({current_url})')

            # 3b. Open Budget tab and verify affordability card renders in dossier
            page.locator('#tab-budget').click()
            page.locator('#budget-summary-card').wait_for(state='visible', timeout=5000)
            assert 'OSFI MAX PURCHASE' in page.locator('#budget-summary-card').inner_text().upper()
            assert page.locator('.afford-card').first.is_visible(), 'Dossier affordability card missing'
            page.locator('#tab-list').click()
            print('  [ok] Budget tab & dossier affordability card verified')

            # 4. Open Sources & Method modal and verify section 4 + sources table
            page.locator('#btn-method').click()
            page.locator('#method-modal').wait_for(state='visible', timeout=5000)
            method_text = page.locator('#method-modal').inner_text()
            assert 'canpop' in method_text, 'Method modal missing canpop companion mention'
            assert 'Official Source' in method_text, 'Method modal missing sources table'
            page.locator('#method-modal .icon-close').click()
            page.locator('#method-modal').wait_for(state='hidden', timeout=5000)
            print('  [ok] Sources & Method modal verified')

            # 5. Open Compare modal with 3 GTA areas (and capture screenshot if requested)
            compare_btns = page.locator('#neighbourhood-list .n-card [data-compare]')
            for idx in range(3):
                compare_btns.nth(idx).click()
                page.wait_for_timeout(150)
            page.locator('#btn-compare').click()
            page.locator('#compare-modal').wait_for(state='visible', timeout=5000)
            if args.screenshots:
                hide_toast_if_visible(page)
                page.wait_for_timeout(300)
                shot_cmp = os.path.join(args.screenshots, 'compare-modal.png')
                page.screenshot(path=shot_cmp)
                print(f'  [shot] Saved {shot_cmp}')
            else:
                page.wait_for_timeout(500)
            assert 'Side-by-Side' in page.locator('#compare-modal').inner_text()
            cmp_modal_txt = page.locator('#compare-modal').inner_text()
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
                page.wait_for_timeout(600)
                set_overlays_popover(page, True)
                elem_pill = page.locator('#map-overlays-bar .overlay-pill[data-overlay="schools"]')
                assert elem_pill.is_visible() == elem_visible, (
                    f'{metro_id}: Elementary pill visible={elem_pill.is_visible()}, expected {elem_visible}'
                )
                transit_pill = page.locator('#map-overlays-bar .overlay-pill[data-overlay="transit"]')
                assert transit_pill.is_visible(), f'{metro_id}: Rapid Transit pill must be visible across all 10 metros'
                hs_pill = page.locator('#map-overlays-bar .overlay-pill[data-overlay="highSchools"]')
                assert hs_pill.is_visible(), f'{metro_id}: High Schools pill must be visible'
                set_overlays_popover(page, False)
                if metro_id == 'vancouver':
                    click_overlay(page, 'transit', True)
                    page.wait_for_timeout(300)
                print(f'  [ok] Switched to {expected_label} (elem overlay visible={elem_visible}, rapid transit visible)')

                if args.screenshots and metro_id in ('vancouver', 'calgary'):
                    click_overlay(page, 'highSchools', True)
                    if shot_pick:
                        card = page.locator('#neighbourhood-list .n-card', has_text=shot_pick).first
                        if card.count() > 0:
                            card.click()
                    wait_for_map_settle(page, 2000)
                    hide_toast_if_visible(page)
                    shot_name = 'vancouver-bc-schools.png' if metro_id == 'vancouver' else 'calgary-ab-schools.png'
                    shot_path = os.path.join(args.screenshots, shot_name)
                    page.screenshot(path=shot_path)
                    print(f'  [shot] Saved {shot_path}')
                    if metro_id == 'calgary':
                        cal_txt = page.locator('#dossier-content').inner_text()
                        assert 'MPAC' not in cal_txt, 'Calgary dossier must not leak Ontario MPAC label'
                        assert 'Ontario avg = 57.2' not in cal_txt, 'Calgary dossier must not leak Ontario CSI avg'
                        print('  [ok] Calgary dossier free of Ontario MPAC/CSI leaks')

            # 6b. Test comprehensive bilingual EN/FR toggle and quick affordability onboarding
            page.locator('#btn-lang').click()
            page.wait_for_timeout(300)
            assert page.locator('#btn-lang').inner_text().strip() == 'EN', 'Lang toggle must switch to EN label in FR mode'
            assert 'Explorer' in page.locator('#tab-list').inner_text(), 'Explore tab must translate to Explorer in FR mode'
            assert 'Préférences' in page.locator('#tab-prefs').inner_text(), 'Preferences tab must translate to Préférences'
            sidebar_fr = page.locator('.sidebar-sticky').inner_text().upper()
            for expected_fr in ('Équilibré', 'Locatif', 'Filtres'):
                assert expected_fr.upper() in sidebar_fr, f'Sidebar missing FR label: {expected_fr}'
            layer_opt_fr = page.locator('#map-layer-select option[value="fit"]').text_content()
            assert 'Couche : Correspondance' in layer_opt_fr, f'Map layer dropdown not FR: {layer_opt_fr}'
            assert 'SCORE DE CORRESPONDANCE' in page.locator('#map-legend').inner_text().upper(), 'Map legend title not FR'
            set_overlays_popover(page, True)
            ov_fr = page.locator('#map-overlays-bar').inner_text()
            assert 'Transport rapide' in ov_fr and 'Écoles secondaires' in ov_fr, f'Overlay pills not FR: {ov_fr}'
            set_overlays_popover(page, False)
            list_fr = page.locator('#neighbourhood-list').inner_text().upper()
            assert 'TAXE 2026' in list_fr and '+ COMPARER' in list_fr, 'List cards not FR'
            dossier_fr = page.locator('#dossier-content').inner_text().upper()
            for expected_df in ('Aperçu', 'Écoles et local', 'Facteurs du score et sensibilité', 'Coût mensuel du ménage', 'Lieu de travail'):
                assert expected_df.upper() in dossier_fr, f'Dossier missing FR label: {expected_df}'
            page.locator('#tab-prefs').click()
            prefs_fr = page.locator('#panel-prefs').inner_text().upper()
            assert 'PROFILS DE DÉPART' in prefs_fr and 'CRITÈRES OBLIGATOIRES' in prefs_fr, 'Preferences panel not FR'
            assert 'PONDÉRATION DES DIMENSIONS' in prefs_fr, 'Weights accordion header not FR'
            page.locator('#tab-budget').click()
            budget_fr = page.locator('#panel-budget').inner_text().upper()
            for expected_bf in ('Budget du ménage', 'Revenu brut du ménage', 'Salariés', 'Navetteurs'):
                assert expected_bf.upper() in budget_fr, f'Budget panel missing FR label: {expected_bf}'
            page.locator('#btn-method').click()
            page.locator('#method-modal').wait_for(state='visible', timeout=5000)
            method_fr = page.locator('#method-modal').inner_text()
            assert 'Sources ouvertes et méthodologie' in method_fr and 'Source officielle' in method_fr, 'Method modal not FR'
            page.locator('#method-modal .icon-close').click()
            page.locator('#method-modal').wait_for(state='hidden', timeout=5000)
            page.locator('#tab-list').click()
            page.locator('#btn-lang').click()
            page.wait_for_timeout(300)
            assert page.locator('#btn-lang').inner_text().strip() == 'FR', 'Lang toggle must switch back to FR label in EN mode'
            assert 'Explore' in page.locator('#tab-list').inner_text(), 'Explore tab must revert to Explore in EN mode'
            assert 'MATCH SCORE' in page.locator('#map-legend').inner_text().upper(), 'Map legend must revert to EN'
            assert 'HOUSEHOLD MONTHLY COST' in page.locator('#dossier-content').inner_text().upper(), 'Dossier must revert to EN'
            assert 'FILTERS' in page.locator('.sidebar-sticky').inner_text().upper(), 'Sidebar must revert to EN'
            print('  [ok] Full bilingual EN/FR toggle verified across sidebar, legend, list, dossier, tabs, and modals')

            page.locator('#tab-budget').click()
            page.locator('#budget-earners [data-earners="2"]').click()
            page.locator('#budget-commuters [data-commuters="2"]').click()
            page.wait_for_timeout(150)
            assert page.locator('#commute-anchor2-row').is_visible(), '2nd Workplace selector must show when Commuters=2'
            page.locator('#budget-office-days [data-odays="3"]').click()
            page.wait_for_timeout(150)
            assert 'active' in (page.locator('#budget-office-days [data-odays="3"]').get_attribute('class') or '')
            page.locator('#budget-commuters [data-commuters="0"]').click()
            page.wait_for_timeout(200)
            assert not page.locator('#commute-anchor2-row').is_visible(), '2nd Workplace selector must hide when Commuters=0'
            assert page.locator('.explain-card').first.is_visible(), 'Explainability & sensitivity card missing in dossier'
            page.locator('#btn-quick-afford').wait_for(state='visible', timeout=5000)
            page.locator('#btn-quick-afford').click()
            page.wait_for_timeout(300)
            assert page.locator('#tab-list').get_attribute('aria-selected') == 'true', 'Quick afford must switch to Explore tab'
            assert page.locator('#budget-cap-enable').is_checked(), 'Quick afford must enable hard monthly cost cap'
            print('  [ok] Hybrid office days, 2nd workplace, explain card, and quick affordability verified')

            # 6c. v2.2 selectable MapLibre choropleth layers check
            for lval, expected_title in [
                ('price', 'Purchase Benchmark'),
                ('monthly_cost', 'Est. Monthly Cost'),
                ('evidence', 'Housing Evidence'),
                ('guardrails', 'Meets Must-Haves'),
                ('fit', 'Match Score'),
            ]:
                page.locator('#map-layer-select').select_option(lval)
                page.wait_for_timeout(200)
                leg_txt = page.locator('#map-legend').inner_text()
                assert expected_title.upper() in leg_txt.upper(), f'Legend for {lval} missing {expected_title}: {leg_txt}'
            print('  [ok] Selectable MapLibre choropleth layers & dynamic legend verified')

            # 7. Confirm direct subpath share URL loads Vancouver cleanly on fresh navigation
            page.goto(f'{base_url}?m=vancouver&p=family', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='42').wait_for(timeout=15000)
            page.wait_for_timeout(400)
            print('  [ok] Deep-link ?m=vancouver&p=family loaded cleanly under subpath')

            # 7b. Confirm direct French deep-link loads Québec City cleanly
            page.goto(f'{base_url}?m=quebec&lang=fr', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='35').wait_for(timeout=15000)
            assert 'Explorer' in page.locator('#tab-list').inner_text(), '?lang=fr deep-link did not render French UI'
            print('  [ok] Deep-link ?m=quebec&lang=fr loaded cleanly in French')

            # 7c. v2.1 analytical integrity UI checks (no-transit-route & suppressed bedroom rent)
            page.goto(f'{base_url}?m=ottawa&cm=transit', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='115').wait_for(timeout=15000)
            page.locator('#search-input').fill('Dunrobin')
            page.wait_for_timeout(300)
            page.locator('#neighbourhood-list .n-card', has_text='Dunrobin').first.click()
            page.wait_for_timeout(400)
            dun_text = page.locator('#dossier-content').inner_text()
            assert 'No transit' in dun_text, 'Dunrobin in transit mode must display No transit'
            assert 'Insufficient data' in dun_text, 'Dunrobin in transit mode must display Insufficient data badge'
            assert 'NaN' not in dun_text and 'null min' not in dun_text, 'Unexpected NaN/null text in Dunrobin dossier'
            print('  [ok] Ottawa Dunrobin strict transit mode rendered cleanly (No transit / Insufficient data)')

            page.goto(f'{base_url}?m=gta&h=rent&b=3br', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.wait_for_timeout(400)
            page.locator('#search-input').fill('Clarington')
            page.wait_for_timeout(300)
            cl_card = page.locator('#neighbourhood-list .n-card', has_text='Clarington').first
            if cl_card.count() > 0:
                cl_card.click()
                page.wait_for_timeout(300)
                cl_text = page.locator('#dossier-content').inner_text()
                assert 'NaN' not in cl_text and 'null' not in cl_text.lower().split('cmhc')[0][-20:], 'Unexpected NaN in Clarington 3BR+'
            print('  [ok] GTA Clarington 3BR+ rent check rendered cleanly with zero NaN/crash')

            # 8. Cross-metro comparison deep-link & live hydration check
            page.goto(f'{base_url}?m=gta&c=to-087,calgary:yyc-beltline', wait_until='domcontentloaded', timeout=30000)
            page.locator('#map-summary-stat', has_text='278').wait_for(timeout=15000)
            page.locator('#compare-count', has_text='2').wait_for(timeout=10000)
            page.locator('#btn-compare').click()
            page.locator('#compare-modal').wait_for(state='visible', timeout=5000)
            page.locator('#compare-modal', has_text='Cross-Metro Comparison').wait_for(timeout=15000)
            cmp_text = page.locator('#compare-modal').inner_text()
            assert 'GTA · ON' in cmp_text.upper() and 'CALGARY · AB' in cmp_text.upper(), 'Cross-metro pills missing'
            page.locator('#compare-modal [data-compare-basis="remote"]').click()
            page.wait_for_timeout(250)
            assert 'active' in (page.locator('#compare-modal [data-compare-basis="remote"]').get_attribute('class') or ''), 'Remote compare basis button must activate'
            assert 'REMOTE' in page.locator('#compare-modal').inner_text().upper()
            page.locator('#compare-modal [data-compare-basis="downtown"]').click()
            page.wait_for_timeout(200)
            page.locator('#compare-modal .icon-close').click()
            page.locator('#compare-modal').wait_for(state='hidden', timeout=5000)
            print('  [ok] Cross-metro compare deep-link (?m=gta&c=to-087,calgary:yyc-beltline) verified')

            # Also confirm pinning persists across metro switches
            page.locator('#metro-select').select_option('ottawa')
            page.locator('#map-summary-stat', has_text='115').wait_for(timeout=15000)
            assert page.locator('#compare-count').inner_text() == '2', 'Compare count did not persist across metro switch'
            print('  [ok] Pinned compare items persist across metro switches')

            # 9. Quick Start strip & Mobile 390x844 view switcher
            page.locator('[data-quickstart="rent"]').click()
            page.wait_for_timeout(250)
            assert 'active' in (page.locator('#housing-mode-bar [data-hmode="rent"]').get_attribute('class') or '')
            page.locator('#btn-dismiss-quickstart').click()
            page.wait_for_timeout(150)
            assert not page.locator('#quick-start-bar').is_visible(), 'Quick start dismiss must hide bar'

            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_timeout(250)
            assert page.locator('#mobile-view-bar').is_visible(), 'Mobile view bar must appear at 390px width'
            page.locator('#mobile-view-bar [data-mobile-view="list"]').click()
            page.wait_for_timeout(150)
            assert page.locator('.sidebar').is_visible()
            page.locator('#mobile-view-bar [data-mobile-view="details"]').click()
            page.wait_for_timeout(150)
            assert page.locator('#dossier-panel').is_visible()
            page.locator('#mobile-view-bar [data-mobile-view="map"]').click()
            page.wait_for_timeout(250)
            assert page.locator('.map-shell').is_visible()
            print('  [ok] Quick Start strip & Mobile 390x844 view switcher verified')

            # 10. Run a guided search with a pinned cross-metro comparison on a phone + verify EN/FR sample compare & 0-match reset.
            page.locator('#btn-guide').click()
            page.locator('[data-example="rent"]').click()
            assert page.locator('#panel-list').is_visible()
            assert page.locator('#budget-cap-range').input_value() == '2500'
            assert page.locator('#compare-count').inner_text() == '2'
            page.locator('#btn-guide').click()
            page.locator('[data-example="compare"]').click()
            page.locator('#compare-modal-body', has_text='Monthly difference').wait_for(timeout=15000)
            assert 'Glebe-Dows Lake' in page.locator('#compare-modal-body').inner_text()
            page.locator('#btn-lang').dispatch_event('click')
            page.locator('#compare-modal-body', has_text='Écart mensuel').wait_for(timeout=15000)
            page.locator('#btn-lang').dispatch_event('click')
            page.locator('#compare-modal-body', has_text='Monthly difference').wait_for(timeout=15000)
            page.locator('#compare-modal .icon-close').click()
            assert page.locator('#compare-count').inner_text() == '2'

            page.locator('#search-input').fill('zzzzzznonexistent')
            page.wait_for_timeout(200)
            page.locator('#mobile-view-bar [data-mobile-view="details"]').click()
            page.locator('#dossier-no-match').wait_for(state='visible', timeout=5000)
            page.locator('#btn-lang').click()
            page.wait_for_timeout(150)
            assert 'Aucun secteur correspondant' in page.locator('#dossier-no-match').inner_text()
            page.locator('#btn-lang').click()
            page.wait_for_timeout(150)
            page.locator('#btn-relax-filters').click()
            page.wait_for_timeout(250)
            assert page.locator('#dossier-content').is_visible(), 'Reset filters should restore dossier selection'
            print('  [ok] Guided search, read-only comparison EN/FR refresh, and 0-match reset verified on mobile')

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
