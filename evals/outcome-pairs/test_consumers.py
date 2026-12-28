import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / '.agents/skills/wf-improve/consumers.py'


class Consumers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write('lib/base.ts', 'export const scale = x => x')
        self.write('one.ts', "import { scale as calc } from '@/lib/base'")
        self.write('two.js', "import {scale} from './lib/base.js'")
        self.write('a.ts', "import {x} from './one'")
        self.write('b.ts', "export { y } from './one'")
        self.write('job.tsx', "import {x} from './a'\nimport {y} from './b'")
        self.write('loop.ts', "import {x} from './job'")
        self.write('unrelated.ts', "import {scale} from './other'")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)

    def scan(self, symbol='scale', expected=0):
        p = subprocess.run([sys.executable, '-I', TOOL, self.root, 'lib/base.ts', symbol],
                           capture_output=True, text=True, timeout=5)
        self.assertEqual(p.returncode, expected, p.stderr)
        return json.loads(p.stdout)

    def test_discover_and_remove_branch(self):
        report = self.scan()
        self.assertEqual(set(report['branches']), {'one.ts', 'two.js'})
        self.assertEqual(report['branches']['one.ts']['joins']['job.tsx'],
                         [['one.ts','a.ts','job.tsx'], ['one.ts','b.ts','job.tsx']])
        self.assertEqual(report['branches']['two.js']['joins'], {})
        self.write('b.ts', "import {x} from './loop'")
        self.assertEqual(self.scan()['branches']['one.ts']['joins'], {})
        self.write('new.js', "import {scale} from './lib/base'")
        self.assertIn('new.js', self.scan()['branches'])

    def test_cross_record_decisions(self):
        self.write('job.tsx', """import {x} from './a'
import {y} from './b'
const delta = current.total - previous.total
const same = a?.key === b?.key
const retry = order.start < order.end
const show = live.count > 0""")
        self.assertEqual(self.scan()['comparisons'], {'job.tsx': [3, 4]})

    def test_unequal_depth_and_separate_direct_consumers(self):
        self.write("saved.ts", "export {x} from './a'")
        self.write("retry.ts", "import {x} from './saved'\nimport {y} from './b'\nconst ok = a.n!==b.n")
        self.write("total.ts", "import {x} from './one'\nimport {y} from './two'\nconst result = a.n + b.n")
        report = self.scan()
        self.assertIn(["one.ts", "a.ts", "saved.ts", "retry.ts"],
                      report['branches']['one.ts']['joins']['retry.ts'])
        self.assertIn('total.ts', report['shared'])
        self.assertEqual(report['comparisons'], {'retry.ts': [3], 'total.ts': [3]})

    def test_unseen_is_not_a_safety_verdict(self):
        self.write('x.ts', "import {x} from './one'\nimport {y} from './two'\nconst total = a.n + b.n")
        def unseen(seen):
            result = subprocess.run([sys.executable, '-I', TOOL, self.root, 'lib/base.ts', 'scale', '--unseen'],
                                    input=seen, capture_output=True, text=True, check=True)
            return json.loads(result.stdout)
        report = unseen('a.ts\nb.ts\n')
        self.assertEqual(report['candidates'][0], {'file': 'x.ts', 'lines': [3]})
        self.assertIn({'file': 'job.tsx', 'lines': []}, report['candidates'])
        self.assertNotIn('x.ts', [c['file'] for c in unseen('x.ts')['candidates']])
        self.assertEqual(unseen('one.ts\ntwo.js\nx.ts\njob.tsx')['candidates'], [])

    def test_shortlist_keeps_count_and_full_inventory(self):
        for i in range(9):
            self.write(f'load{i}.ts', "import {scale} from './lib/base'")
        result = subprocess.run([sys.executable, '-I', TOOL, self.root, 'lib/base.ts', 'scale', '--unseen'],
                                input='', capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(len(report['candidates']), 5)
        self.assertEqual(report['remaining'], 7)
        self.assertEqual(len(self.scan()['branches']), 11)

    def test_incomplete_inputs(self):
        self.assertFalse(self.scan('unknown', 1)['branches'])
        (self.root / 'alias.ts').symlink_to(self.root / 'one.ts')
        self.write('lazy.ts', "const y = import('./one')")
        self.write('bad.ts', "import {scale} from './lib/base'\nimport {x} from './missing'")
        r = self.scan()
        self.assertNotIn('alias.ts', r['branches'])
        for path in ('alias.ts', 'lazy.ts', 'bad.ts'):
            self.assertIn(path, r['unchecked'])


if __name__ == '__main__':
    unittest.main()
