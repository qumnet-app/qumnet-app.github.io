"""python3 tool/packs/test_read.py"""
import json, os, re, unittest
import read as R

RULES = {'sites': {}, 'pages': {'a': {'url': 'https://a/', 'watch': r'\|(\d+) บาท', 'known': ['5']}, 'n': {'url': 'https://n/', 'pictures': 'x'}},
         'packs': [{'id': 'one', 'by': 'A', 'gb': 10, 'days': 30, 'price': 100, 'read': '2026-01-01', 'url': 'https://a/1', 'page': 'a', 'find': r'10GB\|([\d,]+) บาท'},
                   {'id': 'vat', 'by': 'A', 'gb': 20, 'days': 30, 'price': 107, 'read': '2026-01-01', 'url': 'https://a/2', 'page': 'a', 'find': r'20GB\|(\d+) บาท', 'vat': 1.07},
                   {'id': 'pic', 'by': 'N', 'gb': 50, 'days': 90, 'price': 599, 'read': '2026-01-01', 'url': 'https://n/', 'page': 'n', 'picture': 'abc'}]}


def run(a, n='abc', old=None):
    packs, notes = R.read(RULES, {'a': a, 'n': n}, old or {}, '2026-01-09')
    return {p['id']: (p['price'], p['read'][-2:]) for p in packs}, notes


class Read(unittest.TestCase):
    def test_same_and_new_price(self):
        got, notes = run('|10GB|120 บาท|20GB|200 บาท|')
        self.assertEqual(got, {'one': (120, '09'), 'vat': (214, '09'), 'pic': (599, '09')})
        self.assertEqual(notes, ['a: new on the page: 120', 'a: new on the page: 200'])

    def test_not_found_wrong_or_two_keeps_the_old(self):
        self.assertEqual(run('|20GB|100 บาท|')[0]['one'], (100, '01'))
        self.assertEqual(run('|10GB|9 บาท|')[0]['one'], (100, '01'))
        self.assertEqual(run('|10GB|1,000 บาท|')[0]['one'], (100, '01'))
        self.assertEqual(run('|10GB|100 บาท|10GB|110 บาท|')[0]['one'], (100, '01'))
        self.assertEqual(run(None)[0]['one'], (100, '01'))
        self.assertEqual(run('', 'other')[0]['pic'], (599, '01'))

    def test_the_old_list_goes_on_unless_the_rules_are_newer(self):
        old = {'packs': [{'id': 'one', 'price': 150, 'read': '2026-01-05'}]}
        self.assertEqual(run('', old=old)[0]['one'], (150, '05'))
        old['packs'][0]['read'] = '2025-12-31'
        self.assertEqual(run('', old=old)[0]['one'], (100, '01'))

    def test_a_damaged_old_list_is_not_gone_on_with(self):
        good = {'id': 'one', 'price': 150, 'read': '2026-01-05'}
        for bad in ([], {'packs': None}, {'packs': [1, None]}, {'packs': [{**good, 'read': '2026-01-10'}]}, {'packs': [{**good, 'read': 'x'}]},
                    {'packs': [{**good, 'price': '150'}]}, {'packs': [{**good, 'price': None}]}, {'packs': [{'id': 'one', 'price': 150}]}):
            self.assertEqual(run('', old=bad)[0]['one'], (100, '01'), bad)

    def test_page_to_text(self):
        self.assertEqual(R.text('<p>1<!-- x -->0GB</p><script>5</script> <b>&nbsp;99 บาท</b>'), '|1 0GB|99 บาท|')

    def test_the_real_rules(self):
        rules = json.load(open(os.path.join(R.HERE, 'rules.json'), encoding='utf8'))
        ids = [p['id'] for p in rules['packs']]
        self.assertEqual(len(ids), len(set(ids)))
        for p in rules['packs']:
            self.assertIn(p['page'], rules['pages'])
            self.assertIn(p['by'], rules['sites'])
            self.assertTrue(p['url'].startswith('https://') and p['price'] > 0 and p['days'] >= 30)
            self.assertTrue('gb' in p or 'mbps' in p)
            if 'find' in p:
                self.assertEqual(re.compile(p['find']).groups, 1)
            else:
                self.assertTrue(p['picture'])


if __name__ == '__main__':
    unittest.main()
