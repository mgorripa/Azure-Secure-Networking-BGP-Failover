import unittest
from unittest.mock import patch
from scripts import failover as f


def path(ip, best=False, aspath='65002 65004'):
    return {'bestpath': best, 'valid': True, 'path': aspath, 'nexthops': [{'ip': ip}]}


class RoutingTests(unittest.TestCase):
    def test_table_json_best_path(self):
        data = {'routes': {f.AGG: [path(f.BACKUP), path(f.PRIMARY, True)]}}
        self.assertEqual(f.next_hop(f.best_path(data, f.AGG)), f.PRIMARY)

    def test_detailed_json(self):
        p = path(f.BACKUP)
        p['bestpath'] = {'overall': True}
        self.assertEqual(f.next_hop(f.best_path({'paths': [p]}, f.AGG)), f.BACKUP)

    def test_missing_route(self):
        self.assertIsNone(f.best_path({'routes': {}}, f.SPECIFIC))
        self.assertIsNone(f.next_hop(None))

    def test_non_best_route(self):
        self.assertIsNone(f.best_path({'routes': {f.AGG: [path(f.PRIMARY)]}}, f.AGG))

    @patch('scripts.failover.kernel_hop', return_value=f.PRIMARY)
    @patch('scripts.failover.table', return_value={'routes': {f.AGG: [path(f.PRIMARY, True), path(f.BACKUP)]}})
    def test_wait_requires_both_paths(self, table, kernel):
        result = f.wait_state(f.AGG, f.PRIMARY, 1, f.SPECIFIC, True)
        self.assertEqual(result['next_hop'], f.PRIMARY)

    @patch('scripts.failover.kernel_hop', return_value=f.BACKUP)
    @patch('scripts.failover.table', return_value={'routes': {f.AGG: [path(f.PRIMARY, True)]}})
    def test_kernel_mismatch_fails(self, table, kernel):
        with self.assertRaises(TimeoutError):
            f.wait_state(f.AGG, f.PRIMARY, 0.01)

    @patch('scripts.failover.kernel_hop', return_value=f.PRIMARY)
    @patch('scripts.failover.table', return_value={'routes': {f.AGG: [path(f.PRIMARY, True)]}})
    def test_single_path_not_accepted_as_baseline(self, table, kernel):
        with self.assertRaises(TimeoutError):
            f.wait_state(f.AGG, f.PRIMARY, 0.01, both_paths=True)

    @patch('scripts.failover.vty')
    def test_primary_shutdown(self, vty):
        f.set_primary(False)
        vty.assert_called_once_with('edge', 'configure terminal', 'router bgp 65001', f'neighbor {f.PRIMARY} shutdown')

if __name__ == '__main__':
    unittest.main()
