import importlib.util
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MOD_PATH = os.path.join(ROOT, 'scripts', 'build_gta_open_data.py')
spec = importlib.util.spec_from_file_location('build_gta_open_data', MOD_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TestGoInboundUnionMins(unittest.TestCase):
    def test_inbound_trip_not_overwritten_by_faster_outbound_express(self):
        stops = {
            'UN': ('Union Station GO', 43.6452, -79.3806),
            'STA': ('Station A GO', 43.5500, -79.6000),
            'STB': ('Station B GO', 43.5000, -79.7000),
        }
        rail_trips = {
            'trip_inbound': 'Lakeshore West',
            'trip_outbound_express': 'Lakeshore West',
        }
        trip_stops = {
            # Inbound: Station A dep 08:00 (480) -> Union arr 08:42 (522) => 42 min
            'trip_inbound': [
                (1, 'STA', 479.0, 480.0),
                (5, 'UN', 522.0, 523.0),
            ],
            # Faster outbound express: Union dep 17:00 (1020) -> Station A arr 17:30 (1050) => 30 min
            # Outbound-only Station B arr 17:48 (1068) => 48 min fallback
            'trip_outbound_express': [
                (1, 'UN', 1019.0, 1020.0),
                (2, 'STA', 1050.0, 1051.0),
                (3, 'STB', 1068.0, 1069.0),
            ],
        }

        mins_by_stop, line_by_stop = mod.compute_go_inbound_union_mins(stops, rail_trips, trip_stops)
        self.assertEqual(mins_by_stop['UN'], 0)
        self.assertEqual(mins_by_stop['STA'], 42, 'Inbound 42 min must not be overwritten by outbound express 30 min')
        self.assertEqual(mins_by_stop['STB'], 48, 'Outbound-only stop should fall back to outbound duration')
        self.assertEqual(line_by_stop['STA'], 'Lakeshore West')


V12_MOD_PATH = os.path.join(ROOT, 'scripts', 'enrich_v12_housing.py')
v12_spec = importlib.util.spec_from_file_location('enrich_v12_housing', V12_MOD_PATH)
v12_mod = importlib.util.module_from_spec(v12_spec)
v12_spec.loader.exec_module(v12_mod)


class TestV12HousingHelpers(unittest.TestCase):
    def test_interpolate_bracket_median(self):
        brackets = [
            (0, 100000, 10),
            (100000, 200000, 40),
            (200000, 300000, 50),
        ]
        # Total=100, median at 50 -> end of 100k-200k bracket => 200,000
        self.assertEqual(v12_mod.interpolate_bracket_median(brackets), 200000)
        self.assertIsNone(v12_mod.interpolate_bracket_median([(0, 100000, 0)]))

    def test_classify_housing_confidence(self):
        self.assertEqual(v12_mod.classify_housing_confidence('census_tract', 'zone', 'a', True, True), 'high')
        self.assertEqual(v12_mod.classify_housing_confidence('neighbourhood', 'zone', 'b', True, True), 'high')
        self.assertEqual(v12_mod.classify_housing_confidence('census_tract', 'cma', 'a', True, True), 'medium')
        self.assertEqual(v12_mod.classify_housing_confidence('census_tract', 'zone', 'd', True, True), 'medium')
        self.assertEqual(v12_mod.classify_housing_confidence('municipality', 'zone', 'a', True, True), 'low')

    def test_parse_cmhc_rmr_workbook_real_toronto_if_cached(self):
        path = os.path.join(ROOT, 'scripts', 'raw', 'v12', 'rmr-toronto-2026-en.xlsx')
        if not os.path.isfile(path):
            self.skipTest('CMHC Toronto workbook not cached locally')
        with open(path, 'rb') as f:
            parsed = v12_mod.parse_cmhc_rmr_workbook(f.read())
        z1 = parsed['zones'].get('Zone 1 - Toronto (Central)')
        self.assertIsNotNone(z1)
        self.assertGreater(z1['rents']['br2'], 2000)
        self.assertIn('Peel Region', parsed['condoRents'])


V13_MOD_PATH = os.path.join(ROOT, 'scripts', 'enrich_v13_routing.py')
v13_spec = importlib.util.spec_from_file_location('enrich_v13_routing', V13_MOD_PATH)
v13_mod = importlib.util.module_from_spec(v13_spec)
v13_spec.loader.exec_module(v13_mod)


class TestV13RoutingHelpers(unittest.TestCase):
    def test_reverse_csa_multi_agency_transfer_and_no_missed_connection(self):
        # Synthetic 2-agency morning timetable:
        # Bus A (dep 08:00 S1 -> arr 08:15 S2)
        # Footpath transfer S2 -> S3 takes 5 min (arr 08:15 -> ready 08:20)
        # Rail B (dep 08:22 S3 -> arr 08:40 S4) reaches target 08:45 (egress 3 min -> latest 08:42)
        # Rail B too-early (dep 08:18 S3 -> arr 08:30 S4) must NOT connect with Bus A arriving 08:15 + 5m = 08:20
        conns = [
            (480, 495, 'A:S1', 'A:S2', 'A:t1', 'AgencyA'),
            (498, 510, 'B:S3', 'B:S4', 'B:early', 'AgencyB'),
            (502, 520, 'B:S3', 'B:S4', 'B:good', 'AgencyB'),
        ]
        conns.sort(key=lambda x: x[0], reverse=True)
        incoming = {
            'B:S3': [('A:S2', 5)],
        }
        dest = [('B:S4', 3)]
        reached = v13_mod.route_reverse_csa(conns, incoming, dest, target_arr_min=525)
        self.assertIn('A:S1', reached)
        latest_dep, transfers, agencies = reached['A:S1']
        self.assertEqual(latest_dep, 480)
        self.assertEqual(transfers, 1)
        self.assertEqual(agencies, frozenset({'AgencyA', 'AgencyB'}))
        # Direct Rail B trip should pick latest feasible departure (08:22 = 502) with 0 transfers
        self.assertEqual(reached['B:S3'][0], 502)
        self.assertEqual(reached['B:S3'][1], 0)


V14_MOD_PATH = os.path.join(ROOT, 'scripts', 'enrich_v14_geo_amenities.py')
v14_spec = importlib.util.spec_from_file_location('enrich_v14_geo_amenities', V14_MOD_PATH)
v14_mod = importlib.util.module_from_spec(v14_spec)
v14_spec.loader.exec_module(v14_mod)


class TestV14GeoAmenitiesHelpers(unittest.TestCase):
    def test_douglas_peucker_simplifies_collinear_points(self):
        line = [[0.0, 0.0], [0.5, 0.0001], [1.0, 0.0], [1.0, 1.0]]
        simp = v14_mod.douglas_peucker(line, epsilon=0.001)
        self.assertEqual(simp, [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])

    def test_geometry_area_ha_handles_holes(self):
        # Approx 1 km x 1 km square at lat 45 (~100 ha) with a ~0.5 km x 0.5 km hole (~25 ha)
        dlat = 1.0 / 111.195
        dlon = 1.0 / (111.195 * 0.70710678)
        outer = [[ -75.0, 45.0 ], [ -75.0 + dlon, 45.0 ], [ -75.0 + dlon, 45.0 + dlat ], [ -75.0, 45.0 + dlat ], [ -75.0, 45.0 ]]
        hole = [[ -75.0 + 0.25 * dlon, 45.0 + 0.25 * dlat ], [ -75.0 + 0.75 * dlon, 45.0 + 0.25 * dlat ], [ -75.0 + 0.75 * dlon, 45.0 + 0.75 * dlat ], [ -75.0 + 0.25 * dlon, 45.0 + 0.75 * dlat ], [ -75.0 + 0.25 * dlon, 45.0 + 0.25 * dlat ]]
        full_ha = v14_mod.geometry_area_ha({'type': 'Polygon', 'coordinates': [outer]})
        net_ha = v14_mod.geometry_area_ha({'type': 'Polygon', 'coordinates': [outer, hole]})
        self.assertAlmostEqual(full_ha, 100.0, delta=1.0)
        self.assertAlmostEqual(net_ha, 75.0, delta=1.0)

    def test_scale_pmd_score_bounds_and_monotonicity(self):
        self.assertIsNone(v14_mod.scale_pmd_score(None, 0.2))
        self.assertEqual(v14_mod.scale_pmd_score(0.0, 0.2), 0)
        self.assertEqual(v14_mod.scale_pmd_score(0.2, 0.2), 100)
        self.assertEqual(v14_mod.scale_pmd_score(0.5, 0.2), 100)
        low = v14_mod.scale_pmd_score(0.02, 0.2)
        mid = v14_mod.scale_pmd_score(0.08, 0.2)
        self.assertTrue(0 < low < mid < 100)


V21_MOD_PATH = os.path.join(ROOT, 'scripts', 'enrich_v21_accuracy.py')
v21_spec = importlib.util.spec_from_file_location('enrich_v21_accuracy', V21_MOD_PATH)
v21_mod = importlib.util.module_from_spec(v21_spec)
v21_spec.loader.exec_module(v21_mod)


class TestV21AccuracyHelpers(unittest.TestCase):
    def test_select_peak_weekday_services_never_merges_mutually_exclusive_windows(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zf:
            # Two disjoint weekday schedules, NO calendar_dates.txt!
            zf.writestr('calendar.txt', (
                'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                'FALL_WK,1,1,1,1,1,0,0,20260901,20261218\n'
                'WINTER_WK,1,1,1,1,1,0,0,20270104,20270430\n'
            ))
            zf.writestr('trips.txt', (
                'route_id,service_id,trip_id\n'
                'R1,FALL_WK,t1\n'
                'R1,FALL_WK,t2\n'
                'R1,WINTER_WK,t3\n'
                'R1,WINTER_WK,t4\n'
                'R1,WINTER_WK,t5\n'
            ))
        buf.seek(0)
        with zipfile.ZipFile(buf, 'r') as zf:
            svcs, sdate = v13_mod._select_peak_weekday_services_with_date(zf)
        self.assertEqual(len(svcs), 1, f'Mutually exclusive weekday schedules must NEVER be merged: {svcs}')
        self.assertEqual(svcs, {'WINTER_WK'})
        self.assertIsNotNone(sdate)
        self.assertTrue('20270104' <= sdate <= '20270430')

    def test_select_peak_weekday_services_avoids_holiday_week(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zf:
            zf.writestr('calendar.txt', (
                'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                'XMAS_WK,1,1,1,1,1,0,0,20261222,20270103\n'
                'REG_WK,1,1,1,1,1,0,0,20270104,20270129\n'
            ))
            zf.writestr('trips.txt', (
                'route_id,service_id,trip_id\n'
                'R1,XMAS_WK,t1\n'
                'R1,XMAS_WK,t2\n'
                'R1,XMAS_WK,t3\n'
                'R1,REG_WK,t4\n'
            ))
        buf.seek(0)
        with zipfile.ZipFile(buf, 'r') as zf:
            svcs, sdate = v13_mod._select_peak_weekday_services_with_date(zf)
        self.assertEqual(svcs, {'REG_WK'}, 'Should prefer non-holiday weekday schedule over Dec 22-Jan 3')
        self.assertTrue('20270104' <= sdate <= '20270129')

    def test_cmhc_polygon_crosswalk_weights_and_no_silent_2br_fallback(self):
        z1_geom = {'type': 'Polygon', 'coordinates': [[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]]]}
        z2_geom = {'type': 'Polygon', 'coordinates': [[[1.0, 0.0], [2.0, 0.0], [2.0, 1.0], [1.0, 1.0], [1.0, 0.0]]]}
        area_geom = {'type': 'Polygon', 'coordinates': [[[0.5, 0.2], [1.5, 0.2], [1.5, 0.8], [0.5, 0.8], [0.5, 0.2]]]}
        cand_zones = [
            {'cma': '9999', 'cmaName': 'test', 'zoneCode': 1, 'zoneLabel': 'Zone 1 - West', 'geom': z1_geom, 'bbox': v21_mod._geom_bbox(z1_geom)},
            {'cma': '9999', 'cmaName': 'test', 'zoneCode': 2, 'zoneLabel': 'Zone 2 - East', 'geom': z2_geom, 'bbox': v21_mod._geom_bbox(z2_geom)},
        ]
        # 750 pop in Zone 1, 250 pop in Zone 2 => 0.75 / 0.25 weights
        db_pts = [(0.7, 0.5, 750), (1.3, 0.5, 250)]
        zw, basis = v21_mod.crosswalk_area_to_zones(area_geom, v21_mod._geom_bbox(area_geom), 1.0, 0.5, cand_zones, db_pts)
        self.assertEqual(basis, 'db_pop')
        self.assertEqual(len(zw), 2)
        self.assertAlmostEqual(zw[0]['weight'], 0.75, places=3)
        self.assertAlmostEqual(zw[1]['weight'], 0.25, places=3)

        # Zone 1 suppresses br3 (None); Zone 2 only has 0.25 weight (<0.50) => aggregated br3 MUST be None / unavailable
        wb_by_cma = {
            '9999': {
                'name': 'test',
                'cmaFallbackKey': 'Test CMA',
                'zoneByNum': {1: 'Zone 1 - West', 2: 'Zone 2 - East'},
                'parsed': {
                    'period': 'Oct 2026',
                    'zones': {
                        'Zone 1 - West': {'rents': {'studio': 1200, 'br1': 1600, 'br2': 2000, 'br3': None}, 'quality': {'studio': 'a', 'br1': 'a', 'br2': 'a', 'br3': None}},
                        'Zone 2 - East': {'rents': {'studio': 1000, 'br1': 1400, 'br2': 1800, 'br3': 2400}, 'quality': {'studio': 'a', 'br1': 'a', 'br2': 'a', 'br3': 'b'}},
                        'Test CMA': {'rents': {'studio': 1150, 'br1': 1550, 'br2': 1950, 'br3': 2450}, 'quality': {'studio': 'a', 'br1': 'a', 'br2': 'a', 'br3': 'a'}},
                    },
                    'vacancy': {'Zone 1 - West': {'rate': 2.0}, 'Zone 2 - East': {'rate': 4.0}, 'Test CMA': {'rate': 2.5}},
                },
            }
        }
        agg = v21_mod.aggregate_zone_rents(zw, wb_by_cma)
        self.assertEqual(agg['rentGeoMethod'], 'polygon_crosswalk')
        self.assertEqual(agg['rents']['br2'], 1950)
        self.assertEqual(agg['rentStatus']['br2'], 'observed')
        self.assertIsNone(agg['rents']['br3'], 'Suppressed br3 must stay None — never fall back to br2')
        self.assertEqual(agg['rentStatus']['br3'], 'unavailable')
        self.assertAlmostEqual(agg['vacancyPct'], 2.5, places=1)


V22_MOD_PATH = os.path.join(ROOT, 'scripts', 'enrich_v22_assessments.py')
v22_spec = importlib.util.spec_from_file_location('enrich_v22_assessments', V22_MOD_PATH)
v22_mod = importlib.util.module_from_spec(v22_spec)
v22_spec.loader.exec_module(v22_mod)


class TestV22AssessmentsHelpers(unittest.TestCase):
    def test_apply_assessment_record_threshold_and_confidence_upgrade(self):
        area = {
            'census': {'medianIncome': 100000, 'medianDwellingValue': 500000},
            'housing': {
                'incomeScope': 'census_tract',
                'rentScope': 'zone',
                'rentStatus': {'br2': 'observed'},
                'rentQuality': {'br2': 'a'},
                'dwellingValueScope': 'municipality',
                'confidence': 'medium',
            },
        }
        # Below MIN_PARCELS threshold (count=3 < 5): must NOT overwrite
        tiny = {'all': {'count': 3, 'median': 900000}, 'ground': {'count': 3, 'median': 900000}, 'condo': None}
        self.assertFalse(v22_mod.apply_assessment_record(area, tiny, 'Test Roll'))
        self.assertEqual(area['census']['medianDwellingValue'], 500000)

        # Valid sample: ground >= 5, condo < 5 => upgrades all & ground, leaves condo None, upgrades confidence to high
        valid = {
            'all': {'count': 120, 'median': 642400},
            'ground': {'count': 118, 'median': 645600},
            'condo': {'count': 2, 'median': 310000},
        }
        self.assertTrue(v22_mod.apply_assessment_record(area, valid, 'Test Roll 2026'))
        self.assertEqual(area['census']['medianDwellingValue'], 642000)
        self.assertEqual(area['census']['medianGroundOrientedValue'], 646000)
        self.assertIsNone(area['census']['medianApartmentValue'])
        self.assertEqual(area['census']['priceToIncome'], 6.4)
        self.assertEqual(area['housing']['dwellingValueScope'], 'neighbourhood_assessment_2026')
        self.assertEqual(area['housing']['confidence'], 'high')


v23_spec = importlib.util.spec_from_file_location(
    'enrich_v23_data',
    os.path.join(ROOT, 'scripts', 'enrich_v23_data.py'),
)
v23_mod = importlib.util.module_from_spec(v23_spec)
v23_spec.loader.exec_module(v23_mod)


class TestV23DataHelpers(unittest.TestCase):
    def test_calibrate_toronto_structure_record_preserves_2021_vintage(self):
        area = {
            'region': 'Toronto',
            'census': {'medianDwellingValue': 1000000, 'medianIncome': 100000, 'freeholdPct': 50, 'apartmentPct': 50},
            'housing': {'dwellingValueScope': 'neighbourhood', 'confidence': 'medium', 'evidence': {'price': 'neighbourhood'}},
        }
        self.assertTrue(v23_mod.calibrate_toronto_structure_record(area))
        self.assertLess(area['census']['medianApartmentValue'], area['census']['medianDwellingValue'])
        self.assertGreater(area['census']['medianGroundOrientedValue'], area['census']['medianDwellingValue'])
        self.assertEqual(area['housing']['dwellingValueScope'], 'neighbourhood_census_2021')
        self.assertEqual(area['housing']['evidence']['price'], 'neighbourhood_census_2021')
        self.assertEqual(area['housing']['confidence'], 'medium')

        non_to = {
            'region': 'Peel',
            'census': {'medianDwellingValue': 900000, 'freeholdPct': 60, 'apartmentPct': 40},
            'housing': {'dwellingValueScope': 'municipality'},
        }
        self.assertFalse(v23_mod.calibrate_toronto_structure_record(non_to))


v24_spec = importlib.util.spec_from_file_location(
    'enrich_v24_ct_prices',
    os.path.join(ROOT, 'scripts', 'enrich_v24_ct_prices.py'),
)
v24_mod = importlib.util.module_from_spec(v24_spec)
v24_spec.loader.exec_module(v24_mod)


class TestV24CtPricesHelpers(unittest.TestCase):
    def test_apply_ct_preserves_2026_assessments_and_upgrades_muni_areas(self):
        cts = [
            {'ten_tot': 1000, 'ten_own': 700, 'ten_rnt': 300, 'cnd_tot': 1000, 'cnd_yes': 250, 'cnd_no': 750,
             'st_tot': 1000, 'st_det': 400, 'st_semi': 100, 'st_row': 100, 'st_dup': 50, 'st_apt_lt5': 150, 'st_apt_5p': 200,
             'own_hh': 700, 'own_stress': 22.0, 'med_val': 850000, 'rnt_hh': 300, 'rnt_stress': 38.0},
            {'ten_tot': 800, 'ten_own': 500, 'ten_rnt': 300, 'cnd_tot': 800, 'cnd_yes': 200, 'cnd_no': 600,
             'st_tot': 800, 'st_det': 300, 'st_semi': 50, 'st_row': 50, 'st_dup': 50, 'st_apt_lt5': 150, 'st_apt_5p': 200,
             'own_hh': 500, 'own_stress': 25.0, 'med_val': 750000, 'rnt_hh': 300, 'rnt_stress': 42.0},
        ]
        # Municipal area gets CT prices + tenure + condo + stress
        muni = {
            'region': 'Ottawa',
            'census': {'medianIncome': 100000, 'medianDwellingValue': 600000},
            'housing': {
                'incomeScope': 'census_tract', 'rentScope': 'zone',
                'rentStatus': {'br2': 'observed'}, 'rentQuality': {'br2': 'a'},
                'dwellingValueScope': 'municipality', 'confidence': 'medium',
            },
        }
        ua, up = v24_mod.apply_ct_aggregate_to_area(muni, cts, ratio=1.30)
        self.assertTrue(ua and up)
        self.assertEqual(muni['housing']['dwellingValueScope'], 'census_tract_2021')
        self.assertEqual(muni['housing']['tenureScope'], 'census_tract')
        self.assertEqual(muni['housing']['condoScope'], 'census_tract')
        self.assertEqual(muni['census']['medianDwellingValue'], 808000)
        self.assertEqual(muni['housing']['confidence'], 'high')

        # 2026 municipal assessment price MUST NOT be overwritten
        assessed = {
            'region': 'Calgary',
            'census': {'medianIncome': 100000, 'medianDwellingValue': 620000},
            'housing': {
                'incomeScope': 'census_tract', 'rentScope': 'zone',
                'rentStatus': {'br2': 'observed'}, 'rentQuality': {'br2': 'a'},
                'dwellingValueScope': 'neighbourhood_assessment_2026', 'confidence': 'high',
            },
        }
        ua2, up2 = v24_mod.apply_ct_aggregate_to_area(assessed, cts, ratio=1.30)
        self.assertTrue(ua2)
        self.assertFalse(up2)
        self.assertEqual(assessed['census']['medianDwellingValue'], 620000)
        self.assertEqual(assessed['housing']['dwellingValueScope'], 'neighbourhood_assessment_2026')


class TestV25VacantRentAndGoFares(unittest.TestCase):
    def test_detect_cmhc_vacant_cols_ignores_title_row_mentioning_vacant_occupied(self):
        rows = [
            {0: '1.1.9 Private Apartment Average Rents ($) of Vacant and Occupied Units by Zone - Test CMA'},
            {0: 'Y/N: Are vacant units higher than occupied units?'},
            {1: 'Studio', 6: '1 Bedroom', 11: '2 Bedroom', 16: '3 Bedroom +'},
            {0: 'Zone', 1: 'Vacant Units', 3: 'Occupied Units', 6: 'Vacant Units', 8: 'Occupied Units', 11: 'Vacant Units', 13: 'Occupied Units', 16: 'Vacant Units', 18: 'Occupied Units'},
        ]
        cols = v12_mod._detect_cmhc_vacant_cols(rows)
        self.assertEqual(cols['studio'], (1, 2, 3, 4))
        self.assertEqual(cols['br2'], (11, 12, 13, 14))
        self.assertEqual(cols['br3'], (16, 17, 18, 19))

    def test_parse_zone_range_groups_orders_narrowest_first(self):
        vac = {
            'Zone 15 - North York (Southwest)': {'vacant': {}},
            'City of Toronto (Zones 1-17)': {'vacant': {'br2': 2445}},
            'North York (Zones 13-17)': {'vacant': {'br2': 2088}},
            'North-Shore (Zones 25-29, 39)': {'vacant': {'br2': 1924}},
        }
        groups = v21_mod._parse_zone_range_groups(vac)
        self.assertEqual(groups[0][1], 'North York (Zones 13-17)')
        self.assertIn(15, groups[0][0])
        self.assertEqual(groups[1][1], 'North-Shore (Zones 25-29, 39)')
        self.assertIn(39, groups[1][0])
        self.assertEqual(groups[2][1], 'City of Toronto (Zones 1-17)')

    def test_reverse_csa_tracks_go_boarding_and_alighting_fare_zones(self):
        # MiWay bus -> GO Port Credit (z=10) -> GO Mimico (z=79) -> GO Union (z=02)
        conns = [
            (470, 480, 'MiWay:B1', 'MiWay:B2', 'MiWay:t1', 'MiWay'),
            (486, 496, 'GO:PC', 'GO:MI', 'GO:train1', 'GO'),
            (497, 510, 'GO:MI', 'GO:UN', 'GO:train1', 'GO'),
        ]
        conns.sort(key=lambda x: x[0], reverse=True)
        incoming = {'GO:PC': [('MiWay:B2', 5)]}
        dest = [('GO:UN', 3)]
        go_zones = {'GO:PC': '10', 'GO:MI': '79', 'GO:UN': '02'}
        reached = v13_mod.route_reverse_csa(conns, incoming, dest, target_arr_min=525, go_stop_zones=go_zones)
        self.assertIn('MiWay:B1', reached)
        dep, tx, ags, first_gz, last_gz = reached['MiWay:B1']
        self.assertEqual(dep, 470)
        self.assertEqual(tx, 1)
        self.assertEqual(ags, frozenset({'MiWay', 'GO'}))
        self.assertEqual((first_gz, last_gz), ('10', '02'))

    def test_reverse_csa_actual_arr_excludes_slice_alignment_wait(self):
        # Train departs Port Credit 08:05 (485) -> arrives Union 08:34 (514), egress 3m -> actual arr 08:37 (517)
        # Even when probed against target slice 08:45 (525), door-to-door must be 32m + access, NOT 40m + access!
        conns = [(485, 514, 'GO:PC', 'GO:UN', 'GO:lw1', 'GO')]
        dest = [('GO:UN', 3)]
        go_zones = {'GO:PC': '10', 'GO:UN': '02'}
        reached = v13_mod.route_reverse_csa(conns, {}, dest, target_arr_min=525, go_stop_zones=go_zones, return_actual_arr=True)
        dep, tx, ags, act_arr, fgz, lgz = reached['GO:PC']
        self.assertEqual(dep, 485)
        self.assertEqual(act_arr, 517, 'actual_arr must equal train arrival (514) + egress (3), excluding wait until 525')
        self.assertEqual(act_arr - dep, 32)
        self.assertEqual((fgz, lgz), ('10', '02'))

    def test_calibrate_peak_drive_per_metro_exceeds_free_flow(self):
        self.assertEqual(v13_mod.calibrate_peak_drive(33, 'gta'), 66)
        self.assertEqual(v13_mod.calibrate_peak_drive(17, 'calgary'), 26)
        self.assertEqual(v13_mod.calibrate_peak_drive(25, 'vancouver'), 40)
        self.assertIsNone(v13_mod.calibrate_peak_drive(None, 'gta'))


if __name__ == '__main__':
    unittest.main()
