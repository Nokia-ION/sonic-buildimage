import copy
import re
from unittest.mock import MagicMock, NonCallableMagicMock, patch

import pytest

def mock_is_vrf_name_valid(name):
    return (isinstance(name, str) and name not in ('.', '..') and
            re.fullmatch(r'[A-Za-z0-9_.][A-Za-z0-9_.-]{0,14}', name) is not None)

def mock_is_interface_name_valid(name):
    return isinstance(name, str) and 0 < len(name) < 16

swsscommon_module_mock = MagicMock(
    ConfigDBConnector=NonCallableMagicMock,
    isInterfaceNameValid=mock_is_interface_name_valid,
    isVrfNameValid=mock_is_vrf_name_valid)
# because can’t use dotted names directly in a call, have to create a dictionary and unpack it using **:
mockmapping = {'swsscommon.swsscommon': swsscommon_module_mock}

@patch.dict('sys.modules', **mockmapping)
def test_contructor():
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    daemon.start()
    for table, hdlr in daemon.table_handler_list:
        daemon.config_db.subscribe.assert_any_call(table, hdlr)
    daemon.config_db.pubsub.psubscribe.assert_called_once()
    assert(daemon.config_db.sub_thread.is_alive() == True)
    daemon.stop()
    daemon.config_db.pubsub.punsubscribe.assert_called_once()
    assert(daemon.config_db.sub_thread.is_alive() == False)

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_bgp_key_and_asn_validation(run_cmd):
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    normalize_key = daemon._BGPConfigDaemon__normalize_bgp_table_key
    asn_is_valid = daemon._BGPConfigDaemon__bgp_asn_is_valid
    validate_input = daemon._BGPConfigDaemon__validate_bgp_table_input

    assert normalize_key('BGP_NEIGHBOR', 'default|FC00:10::1') == 'default|fc00:10::1'
    assert normalize_key('BGP_NEIGHBOR', 'default|1234') == 'default|1234'
    assert normalize_key('BGP_NEIGHBOR', 'default|Ethernet0') == 'default|Ethernet0'
    assert normalize_key('BGP_PEER_GROUP', 'Vrf-RED_1|PG_V4-1') == 'Vrf-RED_1|PG_V4-1'
    assert normalize_key('BGP_NEIGHBOR_AF', 'default|10.0.0.1|ipv4_unicast') == \
        'default|10.0.0.1|ipv4_unicast'
    assert normalize_key('BGP_GLOBALS_AF', 'default|l2vpn_evpn') == \
        'default|l2vpn_evpn'
    assert normalize_key('ROUTE_REDISTRIBUTE', 'default|static|bgp|ipv6') == \
        'default|static|bgp|ipv6'

    for table, key in (
            ('BGP_NEIGHBOR', None),
            ('BGP_NEIGHBOR', 'vrf name|10.0.0.1'),
            ('BGP_NEIGHBOR', 'default|peer name'),
            ('BGP_PEER_GROUP', 'default|peer' + chr(39) + 'name'),
            ('BGP_NEIGHBOR_AF', 'default|10.0.0.1'),
            ('BGP_GLOBALS', 'default|extra'),
            ('BGP_GLOBALS_AF', 'default|ipv4_unicast' + chr(39) + '-c-bad'),
            ('BGP_NEIGHBOR_AF', 'default|10.0.0.1|ipv4_multicast'),
            ('ROUTE_REDISTRIBUTE', 'default|static|bgp|l2vpn')):
        assert normalize_key(table, key) is None

    for value in (1, '4294967295'):
        assert asn_is_valid(value)
    for value in (True, 0, '4294967296', '65000x', '9' * 5000):
        assert not asn_is_valid(value)

    assert validate_input('BGP_NEIGHBOR', 'default|10.0.0.1',
                          {'name': 'Edge peer "A"',
                           'shutdown_message': 'planned maintenance'}) == \
        'default|10.0.0.1'

    daemon.metadata_asn = '65000'
    daemon.metadata_handler('DEVICE_METADATA', 'localhost',
                            {'bgp_asn': "65000' -c 'bad"})
    assert daemon.metadata_asn == '65000'

    daemon.bgp_global_handler('BGP_GLOBALS', 'vrf name', {'local_asn': '65000'})
    daemon.bgp_global_handler('BGP_GLOBALS', 'default', {'local_asn': '0'})
    daemon.bgp_global_handler('BGP_GLOBALS', 'default', {'confed_id': '0'})
    daemon.bgp_global_handler('BGP_GLOBALS', 'default',
                              {'confed_peers': ['65001', "65002' -c 'bad"]})
    daemon.bgp_neighbor_handler('BGP_NEIGHBOR', 'default|peer name', {'asn': '65001'})
    daemon.bgp_neighbor_handler('BGP_NEIGHBOR', 'default|10.0.0.1', {'asn': '65001x'})
    daemon.bgp_neighbor_handler('BGP_PEER_GROUP', 'default|PG1', {'local_asn': '0'})
    daemon.bgp_neighbor_handler('BGP_NEIGHBOR', 'default|10.0.0.1',
                                {'peer_group_name': "PG1' -c 'bad"})
    daemon.bgp_neighbor_handler('BGP_NEIGHBOR', 'default|10.0.0.1',
                                {'name': 'edge peer\nexit'})
    daemon.bgp_neighbor_handler('BGP_PEER_GROUP', 'default|PG1',
                                {'auth_password': 'secret\nexit'})
    daemon.bgp_table_handler_common('BGP_GLOBALS_LISTEN_PREFIX', 'default|10.0.0.0/24',
                                    {'peer_group': 'PG1\nbad'})
    run_cmd.assert_not_called()
    assert daemon.bgp_message.empty()
    assert not daemon.table_data_cache


@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_empty_confed_peers_runtime_update_is_normalized(run_cmd):
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    update_bgp = MagicMock()
    daemon._BGPConfigDaemon__update_bgp = update_bgp

    daemon.bgp_global_handler(
        'BGP_GLOBALS', 'default',
        {'local_asn': '65000', 'confed_peers': ['']})

    key, del_table, table, data = daemon.bgp_message.get_nowait()
    assert (key, del_table, table) == ('default', False, 'BGP_GLOBALS')
    assert data['local_asn'].data == '65000'
    assert data['confed_peers'].data == []
    update_bgp.assert_called_once()


@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_unified_replay_validates_bgp_keys_and_asns(run_cmd):
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    daemon.config_db.serialize_key.side_effect = (
        lambda key: '|'.join(key) if isinstance(key, tuple) else key)
    replay_entry = daemon._BGPConfigDaemon__replay_table_entry

    for table, key, data in (
            ('BGP_NEIGHBOR', ('vrf name', '10.0.0.1'), {'asn': '65001'}),
            ('BGP_NEIGHBOR', ('default', 'peer name'), {'asn': '65001'}),
            ('BGP_NEIGHBOR', ('default', '10.0.0.1'), {'asn': "65001' -c 'bad"}),
            ('BGP_NEIGHBOR', ('default', '10.0.0.1'),
             {'peer_group_name': "PG1' -c 'bad"}),
            ('BGP_NEIGHBOR', ('default', '10.0.0.1'),
             {'name': 'edge peer\nexit'}),
            ('BGP_GLOBALS_LISTEN_PREFIX', ('default', '10.0.0.0/24'),
             {'peer_group': 'PG1\nbad'}),
            ('BGP_GLOBALS', 'default', {'local_asn': '0'})):
        replay_entry(table, key, data)

    run_cmd.assert_not_called()
    assert daemon.bgp_message.empty()
    assert not daemon.table_data_cache

    update_bgp = MagicMock()
    daemon._BGPConfigDaemon__update_bgp = update_bgp
    replay_entry('BGP_NEIGHBOR', ('default', 'FC00:10::1'), {'asn': '65001'})
    key, del_table, table, data = daemon.bgp_message.get_nowait()
    assert (key, del_table, table) == ('default|fc00:10::1', False, 'BGP_NEIGHBOR')
    assert data['asn'].data == '65001'
    assert data['asn'].op == 1
    update_bgp.assert_called_once()

    update_bgp.reset_mock()
    replay_entry('BGP_GLOBALS', 'default',
                 {'local_asn': '65000', 'confed_peers': ['']})
    key, del_table, table, data = daemon.bgp_message.get_nowait()
    assert (key, del_table, table) == ('default', False, 'BGP_GLOBALS')
    assert data['local_asn'].data == '65000'
    assert data['confed_peers'].data == []
    update_bgp.assert_called_once()


@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_dequeue_revalidates_dependent_bgp_updates(run_cmd):
    from frrcfgd.frrcfgd import BGPConfigDaemon, CachedDataWithOp
    daemon = BGPConfigDaemon()
    daemon.config_db.serialize_key.side_effect = (
        lambda key: '|'.join(key) if isinstance(key, tuple) else key)
    daemon.config_db.get_table.return_value = {
        ('default', '10.0.0.0/24\nexit'): {'peer_group': 'PG1'},
    }
    apply_dep = daemon._BGPConfigDaemon__apply_dep_vrf_table
    update_bgp = daemon._BGPConfigDaemon__update_bgp

    apply_dep('default', 'BGP_GLOBALS_LISTEN_PREFIX',
              match=lambda data: data.get('peer_group') == 'PG1')
    changed = []
    update_bgp(changed)
    assert changed == []

    daemon.bgp_message.put((
        'default|10.0.0.1', False, 'BGP_NEIGHBOR',
        {'name': CachedDataWithOp('edge peer\nexit',
                                  CachedDataWithOp.OP_ADD)}))
    update_bgp(changed)
    assert changed == []
    run_cmd.assert_not_called()

class CmdMapTestInfo:
    data_buf = {}
    def __init__(self, table, key, data, exp_cmd, no_del = False, neg_cmd = None,
                 chk_data = None, daemons = None, ignore_tail = False):
        self.table_name = table
        self.key = key
        self.data = data
        self.vtysh_cmd = exp_cmd
        self.no_del = no_del
        self.vtysh_neg_cmd = neg_cmd
        self.chk_data = chk_data
        self.daemons = daemons
        self.ignore_tail = ignore_tail
    @classmethod
    def add_test_data(cls, test):
        assert(isinstance(test.data, dict))
        cls.data_buf.setdefault(
                test.table_name, {}).setdefault(test.key, {}).update(test.data)
    @classmethod
    def del_test_data(cls, test):
        assert(test.table_name in cls.data_buf and
               test.key in cls.data_buf[test.table_name])
        cache_data = cls.data_buf[test.table_name][test.key]
        assert(isinstance(test.data, dict))
        for k, v in test.data.items():
            assert(k in cache_data and cache_data[k] == v)
            del(cache_data[k])
    @classmethod
    def get_test_data(cls, test):
        assert(test.table_name in cls.data_buf and
               test.key in cls.data_buf[test.table_name])
        return copy.deepcopy(cls.data_buf[test.table_name][test.key])
    @staticmethod
    def compose_vtysh_cmd(cmd_list, negtive = False):
        result = ['vtysh']
        for cmd in cmd_list:
            cmd = cmd.format('no ' if negtive else '')
            result += ['-c', cmd]
        return result
    def check_running_cmd(self, mock, is_del):
        if is_del:
            vtysh_cmd = self.vtysh_cmd if self.vtysh_neg_cmd is None else self.vtysh_neg_cmd
        else:
            vtysh_cmd = self.vtysh_cmd
        if callable(vtysh_cmd):
            cmds = []
            for call in mock.call_args_list:
                assert(call[0][0] == self.table_name)
                cmds.append(call[0][1])
            vtysh_cmd(is_del, cmds, self.chk_data)
        else:
            if self.ignore_tail is None:
                mock.assert_called_with(self.table_name, self.compose_vtysh_cmd(vtysh_cmd, is_del),
                                        True, self.daemons)
            else:
                mock.assert_called_with(self.table_name, self.compose_vtysh_cmd(vtysh_cmd, is_del),
                                        True, self.daemons, self.ignore_tail)

def hdl_confed_peers_cmd(is_del, cmd_list, chk_data):
    assert(len(chk_data) >= len(cmd_list))
    if is_del:
        chk_data = list(reversed(chk_data))
    for idx, cmd in enumerate(cmd_list):
        # cmd is now a list: ['vtysh', '-c', ..., '-c', last_cmd]
        # Extract last -c value
        last_cmd = cmd[-1] if isinstance(cmd, list) else re.findall(r"-c\s+'([^']+)'\s*", cmd)[-1]
        neg_cmd = False
        if last_cmd.startswith('no '):
            neg_cmd = True
            last_cmd = last_cmd[len('no '):]
        assert(last_cmd.startswith('bgp confederation peers '))
        peer_set = set(last_cmd[len('bgp confederation peers '):].split())
        if is_del or (len(chk_data) >= 3 and idx == 0):
            assert(neg_cmd)
        else:
            assert(not neg_cmd)
        assert(peer_set == chk_data[idx])

conf_cmd = 'configure terminal'
conf_bgp_cmd = lambda vrf, asn: [conf_cmd, 'router bgp %d vrf %s' % (asn, vrf)]
conf_no_bgp_cmd = lambda vrf, asn: [conf_cmd, 'no router bgp %d%s' % (asn, '' if vrf == 'default' else ' vrf %s' % vrf)]
conf_bgp_dft_cmd = lambda vrf, asn: conf_bgp_cmd(vrf, asn) + ['no bgp default ipv4-unicast']
conf_bgp_af_cmd = lambda vrf, asn, af: conf_bgp_cmd(vrf, asn) + ['address-family %s %s' % (af, 'evpn' if af == 'l2vpn' else 'unicast')]

bgp_globals_data = [
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'local_asn': 100},
                       conf_bgp_dft_cmd('default', 100), False, conf_no_bgp_cmd('default', 100), None, None, None),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'router_id': '1.1.1.1'},
                       conf_bgp_cmd('default', 100) + ['{}bgp router-id 1.1.1.1']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'load_balance_mp_relax': 'true'},
                       conf_bgp_cmd('default', 100) + ['{}bgp bestpath as-path multipath-relax ']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'as_path_mp_as_set': 'true'},
                       conf_bgp_cmd('default', 100) + ['bgp bestpath as-path multipath-relax as-set'], False,
                       conf_bgp_cmd('default', 100) + ['bgp bestpath as-path multipath-relax ']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'always_compare_med': 'false'},
                       conf_bgp_cmd('default', 100) + ['no bgp always-compare-med']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'external_compare_router_id': 'true'},
                       conf_bgp_cmd('default', 100) + ['{}bgp bestpath compare-routerid']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'ignore_as_path_length': 'true'},
                       conf_bgp_cmd('default', 100) + ['{}bgp bestpath as-path ignore']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'graceful_restart_enable': 'true'},
                       conf_bgp_cmd('default', 100) + ['{}bgp graceful-restart']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'gr_restart_time': '10'},
                       conf_bgp_cmd('default', 100) + ['{}bgp graceful-restart restart-time 10']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'gr_stale_routes_time': '20'},
                       conf_bgp_cmd('default', 100) + ['{}bgp graceful-restart stalepath-time 20']),
        CmdMapTestInfo('BGP_GLOBALS', 'default', {'gr_preserve_fw_state': 'true'},
                       conf_bgp_cmd('default', 100) + ['{}bgp graceful-restart preserve-fw-state']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'default|ipv4_unicast', {'ebgp_route_distance': '100',
                                                                  'ibgp_route_distance': '115',
                                                                  'local_route_distance': '238'},
                       conf_bgp_af_cmd('default', 100, 'ipv4') + ['{}distance bgp 100 115 238']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'default|ipv6_unicast', {'autort': 'rfc8365-compatible'},
                       conf_bgp_af_cmd('default', 100, 'ipv6') + ['{}autort rfc8365-compatible']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'default|ipv6_unicast', {'advertise-all-vni': 'true'},
                       conf_bgp_af_cmd('default', 100, 'ipv6') + ['{}advertise-all-vni']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'default|ipv6_unicast', {'advertise-svi-ip': 'true'},
                       conf_bgp_af_cmd('default', 100, 'ipv6') + ['{}advertise-svi-ip']),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'local_asn': 200},
                       conf_bgp_dft_cmd('Vrf_red', 200), False, conf_no_bgp_cmd('Vrf_red', 200), None, None, None),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'med_confed': 'true'},
                       conf_bgp_cmd('Vrf_red', 200) + ['{}bgp bestpath med confed']),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'confed_peers': ['2', '10', '5']},
                       hdl_confed_peers_cmd, True, None, [{'2', '10', '5'}]),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'confed_peers': ['10', '8']},
                       hdl_confed_peers_cmd, False, None, [{'2', '5'}, {'8'}, {'10', '8'}]),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'keepalive': '300', 'holdtime': '900'},
                       conf_bgp_cmd('Vrf_red', 200) + ['{}timers bgp 300 900']),
        CmdMapTestInfo('BGP_GLOBALS', 'Vrf_red', {'max_med_admin': 'true', 'max_med_admin_val': '20'},
                       conf_bgp_cmd('Vrf_red', 200) + ['{}bgp max-med administrative 20']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'Vrf_red|ipv4_unicast', {'import_vrf': 'Vrf_test'},
                       conf_bgp_af_cmd('Vrf_red', 200, 'ipv4') + ['{}import vrf Vrf_test']),
        CmdMapTestInfo('BGP_GLOBALS_AF', 'Vrf_red|ipv6_unicast', {'import_vrf_route_map': 'test_map'},
                       conf_bgp_af_cmd('Vrf_red', 200, 'ipv6') + ['{}import vrf route-map test_map']),
]

# Add admin status test cases for BGP_NEIGHBOR_AF and BGP_PEER_GROUP_AF
address_families = ['ipv4', 'ipv6', 'l2vpn']
admin_states = [
    ('true', '{}neighbor {} activate'),
    ('false', '{}no neighbor {} activate'),
    ('up', '{}neighbor {} activate'),
    ('down', '{}no neighbor {} activate')
]

def create_af_test_data(table_name):
    # Start with BGP globals setup
    test_data = [
        CmdMapTestInfo('BGP_GLOBALS', 'default',
                      {'local_asn': '100'},
                      conf_bgp_dft_cmd('default', 100),
                      ignore_tail=None)
    ]
    for af in address_families:
        af_key = f"{af}_{'evpn' if af == 'l2vpn' else 'unicast'}"
        if af == 'ipv4':
            entries = [('PG_IPV4_1', 'default')] if table_name == 'BGP_PEER_GROUP_AF' else \
                      [('10.0.0.1', 'default')]
        elif af == 'ipv6':
            entries = [('PG_IPV6_1', 'default')] if table_name == 'BGP_PEER_GROUP_AF' else \
                      [('2001:db8::1', 'default')]
        else:  # l2vpn case
            entries = [('PG_EVPN_1', 'default')] if table_name == 'BGP_PEER_GROUP_AF' else \
                      [('10.0.0.1', 'default')]

        for entry, vrf in entries:
            for status, cmd_template in admin_states:
                test_data.append(
                    CmdMapTestInfo(
                        table_name,
                        f'{vrf}|{entry}|{af_key}',
                        {'admin_status': status},
                        conf_bgp_af_cmd(vrf, 100, af) + [cmd_template.format('', entry)]
                    )
                )
    return test_data

# Create test data for both neighbor and peer group AF
neighbor_af_data = create_af_test_data('BGP_NEIGHBOR_AF')
peer_group_af_data = create_af_test_data('BGP_PEER_GROUP_AF')

# Create test data for neighbor shutdown
neighbor_shutdown_data = [
    # Set up BGP globals first
    CmdMapTestInfo('BGP_GLOBALS', 'default',
                  {'local_asn': '100'},
                  conf_bgp_dft_cmd('default', 100),
                  ignore_tail=None),
    # Then add neighbor shutdown configuration
    CmdMapTestInfo('BGP_NEIGHBOR', 'default|10.1.1.1',
                  {'admin_status': 'down', 'shutdown_message': 'maintenance'},
                  conf_bgp_cmd('default', 100) + ['{}neighbor 10.1.1.1 shutdown message maintenance']),
    CmdMapTestInfo('BGP_NEIGHBOR', 'default|10.1.1.2',
                  {'admin_status': 'false', 'shutdown_message': 'planned outage'},
                  conf_bgp_cmd('default', 100) + ['{}neighbor 10.1.1.2 shutdown message planned outage']),
    CmdMapTestInfo('BGP_NEIGHBOR', 'default|10.1.1.4',
                  {'admin_status': 'up'},
                  conf_bgp_cmd('default', 100) + ['{}no neighbor 10.1.1.4 shutdown']),
    CmdMapTestInfo('BGP_NEIGHBOR', 'default|10.1.1.5',
                  {'admin_status': 'true'},
                  conf_bgp_cmd('default', 100) + ['{}no neighbor 10.1.1.5 shutdown'])
]

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def data_set_del_test(test_data, run_cmd, skip_del=False):
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    data_buf = {}
    # add data in list
    for test in test_data:
        run_cmd.reset_mock()
        hdlr = [h for t, h in daemon.table_handler_list if t == test.table_name]
        assert(len(hdlr) == 1)
        CmdMapTestInfo.add_test_data(test)
        hdlr[0](test.table_name, test.key, CmdMapTestInfo.get_test_data(test))
        test.check_running_cmd(run_cmd, False)

    if skip_del:
        return

    # delete data in reverse direction
    for test in reversed(test_data):
        if test.no_del:
            continue
        run_cmd.reset_mock()
        hdlr = [h for t, h in daemon.table_handler_list if t == test.table_name]
        assert(len(hdlr) == 1)
        CmdMapTestInfo.del_test_data(test)
        hdlr[0](test.table_name, test.key, CmdMapTestInfo.get_test_data(test))
        test.check_running_cmd(run_cmd, True)

def test_bgp_globals():
    data_set_del_test(bgp_globals_data)

def test_bgp_neighbor_af():
    # The neighbor AF test cases explicitly verify delete behavior, so skip the delete
    # verification data_set_del_test (else it would try the del of 'no ' commands as well and fail)
    data_set_del_test(neighbor_af_data, skip_del=True)

def test_bgp_peer_group_af():
    # The peer group AF test cases explicitly verify delete behavior, so skip the delete
    # verification data_set_del_test (else it would try the del of 'no ' commands as well and fail)
    data_set_del_test(peer_group_af_data, skip_del=True)

def test_bgp_neighbor_shutdown():
    # The neighbor shutdown msg test cases explicitly verify delete behavior, so skip the delete
    # verification data_set_del_test (else it would try the del of 'no ' commands as well and fail)
    data_set_del_test(neighbor_shutdown_data, skip_del=True)


@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_bgp_neighbor_description_injection(run_cmd):
    """Regression test: shell metacharacters in BGP_NEIGHBOR description must be
    passed as a literal vtysh argument, not interpreted by a shell."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()

    # Seed BGP_GLOBALS to set local ASN (reuse existing test data)
    globals_seed = bgp_globals_data[0]  # local_asn = 100
    CmdMapTestInfo.add_test_data(globals_seed)
    bgp_globals_hdlr = [h for t, h in daemon.table_handler_list if t == 'BGP_GLOBALS'][0]
    bgp_globals_hdlr('BGP_GLOBALS', globals_seed.key, CmdMapTestInfo.get_test_data(globals_seed))

    # Now test BGP_NEIGHBOR description with injection payload
    injection_payload = "'; id #"
    run_cmd.reset_mock()
    nbr_test = CmdMapTestInfo(
        'BGP_NEIGHBOR', 'default|10.0.0.1',
        {'name': injection_payload},
        conf_bgp_cmd('default', 100) + [
            'neighbor 10.0.0.1 description {}'.format(injection_payload)
        ]
    )
    CmdMapTestInfo.add_test_data(nbr_test)
    nbr_hdlr = [h for t, h in daemon.table_handler_list if t == 'BGP_NEIGHBOR'][0]
    nbr_hdlr('BGP_NEIGHBOR', nbr_test.key, CmdMapTestInfo.get_test_data(nbr_test))

    # Verify g_run_command was called with a list (shell=False path)
    assert run_cmd.called, "g_run_command was not called for BGP_NEIGHBOR description"
    for call in run_cmd.call_args_list:
        cmd = call[0][1]
        assert isinstance(cmd, list), \
            "command must be a list (shell=False), got string: {}".format(cmd)
        if any('description' in arg for arg in cmd):
            assert any(injection_payload in arg for arg in cmd), \
                "injection payload not found as literal arg: {}".format(cmd)


# Regression tests for BGP peer-group handling in `config load` event order

class PeerGroupHarness:
    """BGPConfigDaemon wired to a dict-backed CONFIG_DB and to a fake bgpd.

    get_table(), get_entry() and serialize_key() stand in for the CONFIG_DB reads
    frrcfgd does when it re-applies dependent rows. run_command() stands in for
    g_run_command(): it records every vtysh command and, like bgpd's "% Configure
    the peer-group first", rejects any command that refers to peer-group PG while
    PG does not exist. The tests use no other peer-group name."""

    def __init__(self, run_cmd):
        from frrcfgd.frrcfgd import BGPConfigDaemon

        self.rows = {}  # CONFIG_DB content: {table: {key: data}}
        self.sent = []  # last '-c' argument of every vtysh call
        self.failed = []  # the rejected ones among them
        self.peer_group_exists = False

        self.daemon = BGPConfigDaemon()
        self.daemon.config_db.serialize_key = self.serialize_key
        self.daemon.config_db.get_table = self.get_table
        self.daemon.config_db.get_entry = self.get_entry
        self.handlers = dict(self.daemon.table_handler_list)
        run_cmd.side_effect = self.run_command

        self.load([('BGP_GLOBALS', 'default', {'local_asn': '100'})])  # neighbor commands need this

    @staticmethod
    def serialize_key(key):
        if isinstance(key, tuple):
            key = '|'.join(key)
        return key

    def get_table(self, table):
        return {
            tuple(key.split('|')): copy.deepcopy(data)
            for key, data in self.rows.get(table, {}).items()
        }

    def get_entry(self, table, key):
        # a missing row is None, like ExtConfigDBConnector.raw_to_typed()
        return copy.deepcopy(self.rows.get(table, {}).get(self.serialize_key(key)))

    def run_command(self, _table, command, *_args):
        success = True
        match cmd := command[-1]:
            case 'neighbor PG peer-group':
                self.peer_group_exists = True
            case 'no neighbor PG':
                self.peer_group_exists = False
            case _ if 'PG' in cmd.split():
                success = self.peer_group_exists

        self.sent.append(cmd)
        if not success:
            self.failed.append(cmd)
        return success

    def load(self, rows):
        """Like `config load`: write all rows first, then deliver the events in
        table/key order. A row with data None is a delete."""
        for table, key, data in rows:
            if data is None:
                self.rows.get(table, {}).pop(key, None)
            else:
                self.rows.setdefault(table, {})[key] = data
        for table, key, data in sorted(rows, key=lambda row: row[:2]):
            data = copy.deepcopy(data)
            self.handlers[table](table, key, data)

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_bgp_peer_group_delete_and_readd(run_cmd):
    """Regression test: deleting a peer-group must evict its BGP_PEER_GROUP and
    BGP_PEER_GROUP_AF rows from the cache, so that re-adding the same rows sends
    `remote-as` and the address-family config to bgpd again."""

    peer_group_rows = [
        ('BGP_PEER_GROUP', 'default|PG', {'peer_type': 'external'}),
        ('BGP_PEER_GROUP_AF', 'default|PG|ipv4_unicast', {'admin_status': 'true'}),
        ('BGP_PEER_GROUP_AF', 'default|PG|ipv6_unicast', {'admin_status': 'true'}),
    ]

    harness = PeerGroupHarness(run_cmd)
    harness.load(peer_group_rows)
    assert 'neighbor PG remote-as external' in harness.sent
    assert harness.sent.count('neighbor PG activate') == 2

    # the AF rows leave the cache together with the group, so their delete events
    # send no `no neighbor PG activate` to a group that is already gone
    harness.sent.clear()
    harness.load([(table, key, None) for table, key, _ in peer_group_rows])
    assert harness.sent == ['no neighbor PG']

    harness.sent.clear()
    harness.load(peer_group_rows)
    assert 'neighbor PG remote-as external' in harness.sent
    assert harness.sent.count('neighbor PG activate') == 2
    assert harness.failed == []

@pytest.mark.parametrize('peer', ['Ethernet0', '10.0.0.1'])
@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_bgp_neighbor_before_peer_group(run_cmd, peer):
    """Regression test: a neighbor processed before its peer-group exists is rejected
    by bgpd and must be re-applied when the BGP_PEER_GROUP row arrives, also for a
    peer-group defined by `peer_type` instead of `asn`."""

    harness = PeerGroupHarness(run_cmd)
    bind_cmd = f'neighbor {peer} peer-group PG'
    harness.load([('BGP_NEIGHBOR', 'default|' + peer, {'peer_group_name': 'PG'})])
    assert harness.failed == [bind_cmd]

    harness.sent.clear()
    harness.failed.clear()
    harness.load([('BGP_PEER_GROUP', 'default|PG', {'peer_type': 'external'})])
    assert bind_cmd in harness.sent
    assert harness.failed == []


def test_bgp_confederation_template():
    """Verify bgpd.conf.db.j2 renders 'bgp confederation identifier/peers'
    from BGP_GLOBALS, and emits nothing when confed is not configured."""
    from jinja2 import Environment, FileSystemLoader
    import os

    template_dir = os.path.join(os.path.dirname(__file__), '..', 'templates', 'bgpd')
    env = Environment(loader=FileSystemLoader(template_dir))
    env.filters['ipv4'] = lambda v: False
    env.filters['ipv6'] = lambda v: False

    template = env.get_template('bgpd.conf.db.j2')

    # Confederation in the default VRF and a non-default VRF. confed is a
    # per-instance knob (FRR installs it under BGP_NODE, which is shared by
    # 'router bgp <asn>' and 'router bgp <asn> vrf <vrf>'), and frrcfgd applies
    # it per VRF, so the template must render it for non-default VRFs too.
    result = template.render(
        BGP_GLOBALS={'default': {'local_asn': '65100',
                                 'confed_id': '100',
                                 'confed_peers': ['65101', '65102']},
                     'Vrf_red': {'local_asn': '65200',
                                 'confed_id': '200',
                                 'confed_peers': ['65201']}}
    )
    assert 'router bgp 65100' in result
    assert 'bgp confederation identifier 100' in result
    assert 'bgp confederation peers 65101 65102' in result
    # The non-default VRF confed lines are emitted under its own instance.
    vrf_section = result[result.index('router bgp 65200 vrf Vrf_red'):]
    assert 'bgp confederation identifier 200' in vrf_section
    assert 'bgp confederation peers 65201' in vrf_section

    # confed_id only, no peers -> identifier renders, no stray peers line.
    result = template.render(
        BGP_GLOBALS={'default': {'local_asn': '65100', 'confed_id': '100'}}
    )
    assert 'bgp confederation identifier 100' in result
    assert 'bgp confederation peers' not in result

    # Empty confed_peers list -> the |length > 0 guard suppresses the line.
    result = template.render(
        BGP_GLOBALS={'default': {'local_asn': '65100', 'confed_peers': []}}
    )
    assert 'bgp confederation peers' not in result

    # No confederation config -> no confederation lines emitted.
    result = template.render(
        BGP_GLOBALS={'default': {'local_asn': '65100'}}
    )
    assert 'bgp confederation' not in result


route_map_ipv6_prefix_set_data = [
    CmdMapTestInfo('ROUTE_MAP', 'RM_V6|10', {'route_operation': 'permit'},
                   [conf_cmd, 'route-map RM_V6 permit 10'], no_del=True, ignore_tail=None),
    CmdMapTestInfo('ROUTE_MAP', 'RM_V6|10', {'match_ipv6_prefix_set': 'PS6'},
                   [conf_cmd, 'route-map RM_V6 permit 10', '{}match ipv6 address prefix-list PS6']),
]

def test_route_map_ipv6_prefix_set():
    data_set_del_test(route_map_ipv6_prefix_set_data)


# OpenConfig's SELF next-hop is stored as 'self' and rendered in FRR's
# spelling; an address is passed through as it is.
route_map_set_next_hop_self_data = [
    CmdMapTestInfo('ROUTE_MAP', 'RM_NHS|10', {'route_operation': 'permit'},
                   [conf_cmd, 'route-map RM_NHS permit 10'], no_del=True, ignore_tail=None),
    CmdMapTestInfo('ROUTE_MAP', 'RM_NHS|10', {'set_next_hop': 'self'},
                   [conf_cmd, 'route-map RM_NHS permit 10', '{}set ip next-hop peer-address']),
]

route_map_set_next_hop_ip_data = [
    CmdMapTestInfo('ROUTE_MAP', 'RM_NHA|10', {'route_operation': 'permit'},
                   [conf_cmd, 'route-map RM_NHA permit 10'], no_del=True, ignore_tail=None),
    CmdMapTestInfo('ROUTE_MAP', 'RM_NHA|10', {'set_next_hop': '10.10.10.1'},
                   [conf_cmd, 'route-map RM_NHA permit 10', '{}set ip next-hop 10.10.10.1']),
]

# FRR's zebra vty has no source-protocol match, so the clause goes to bgpd.
route_map_match_protocol_data = [
    CmdMapTestInfo('ROUTE_MAP', 'RM_SP|10', {'route_operation': 'permit'},
                   [conf_cmd, 'route-map RM_SP permit 10'], no_del=True, ignore_tail=None),
    CmdMapTestInfo('ROUTE_MAP', 'RM_SP|10', {'match_protocol': 'bgp'},
                   [conf_cmd, 'route-map RM_SP permit 10', '{}match source-protocol bgp'], daemons=['bgpd']),
]

def test_route_map_match_protocol():
    data_set_del_test(route_map_match_protocol_data)

def test_route_map_set_next_hop_self():
    data_set_del_test(route_map_set_next_hop_self_data)

def test_route_map_set_next_hop_ip():
    data_set_del_test(route_map_set_next_hop_ip_data)


@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_route_map_prefix_set_family_switch(run_cmd):
    """Moving a statement from an IPv4 to an IPv6 prefix-set in one update
    removes the old match and adds the new one on the same route-map entry."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['PREFIX_SET']('PREFIX_SET', 'PS4', {'mode': 'IPv4'})
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RM_SW|10', {'route_operation': 'permit', 'match_prefix_set': 'PS4'})
    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RM_SW|10', {'route_operation': 'permit', 'match_ipv6_prefix_set': 'PS6'})
    cmds = [call[0][1][-1] for call in run_cmd.call_args_list]
    assert cmds == ['no match ip address prefix-list PS4', 'match ipv6 address prefix-list PS6']


def maximum_prefix_cmds(run_cmd):
    """The maximum-prefix commands issued, with the spaces optional arguments
    leave collapsed."""
    cmds = []
    for call in run_cmd.call_args_list:
        last = ' '.join(call[0][1][-1].split())
        if 'maximum-prefix' in last:
            cmds.append(last)
    return cmds

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_neighbor_maximum_prefix_force(run_cmd):
    """max_prefix_force counts every received prefix against the limit, which
    FRR spells as a trailing force; dropping it reissues the limit without."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})
    key = 'default|10.0.0.1|ipv4_unicast'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100'})
    assert maximum_prefix_cmds(run_cmd) == ['neighbor 10.0.0.1 maximum-prefix 100']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100', 'max_prefix_force': 'true'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100 force'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100', 'max_prefix_warning_threshold': '80',
                                                     'max_prefix_warning_only': 'true', 'max_prefix_force': 'true'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100 80 warning-only force'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100', 'max_prefix_restart_interval': '30'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100 restart 30'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100', 'max_prefix_restart_interval': '30',
                                                     'max_prefix_force': 'true'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100 restart 30 force'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'max_prefix_limit': '100'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor 10.0.0.1 maximum-prefix 100'

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_peer_group_maximum_prefix_force(run_cmd):
    """The peer-group address family shares the mapping."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})
    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP_AF']('BGP_PEER_GROUP_AF', 'default|PG1|ipv6_unicast',
                              {'max_prefix_limit': '50', 'max_prefix_force': 'true'})
    assert maximum_prefix_cmds(run_cmd)[-1] == 'neighbor PG1 maximum-prefix 50 force'

def neighbor_cmds(run_cmd, word):
    """The neighbor commands issued that carry word, with the spaces optional
    arguments leave collapsed."""
    cmds = []
    for call in run_cmd.call_args_list:
        last = ' '.join(call[0][1][-1].split())
        if word in last:
            cmds.append(last)
    return cmds

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_neighbor_tcp_mss(run_cmd):
    """tcp_mss sets the TCP maximum segment size of the session, for a neighbor
    and a peer-group alike; clearing it removes the setting."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR']('BGP_NEIGHBOR', 'default|10.0.0.1', {'asn': '200', 'tcp_mss': '1400'})
    assert neighbor_cmds(run_cmd, 'tcp-mss') == ['neighbor 10.0.0.1 tcp-mss 1400']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR']('BGP_NEIGHBOR', 'default|10.0.0.1', {'asn': '200'})
    assert neighbor_cmds(run_cmd, 'tcp-mss') == ['no neighbor 10.0.0.1 tcp-mss 1400']

    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', {'asn': '300', 'tcp_mss': '1200'})
    assert neighbor_cmds(run_cmd, 'tcp-mss') == ['neighbor PG1 tcp-mss 1200']

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_neighbor_addpath_tx_best_selected(run_cmd):
    """tx_add_best_path_count advertises that many best paths per prefix, for a
    neighbor and a peer-group address family alike. FRR's no form of it also
    clears addpath-tx-all-paths, so a switch to all paths removes the count
    first."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})
    key = 'default|10.0.0.1|ipv4_unicast'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_best_path_count': '3'})
    assert neighbor_cmds(run_cmd, 'addpath') == ['neighbor 10.0.0.1 addpath-tx-best-selected 3']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_best_path_count': '2'})
    assert neighbor_cmds(run_cmd, 'addpath')[-1] == 'neighbor 10.0.0.1 addpath-tx-best-selected 2'

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_paths': 'tx_all_paths'})
    assert neighbor_cmds(run_cmd, 'addpath') == ['no neighbor 10.0.0.1 addpath-tx-best-selected 2',
                                                 'neighbor 10.0.0.1 addpath-tx-all-paths']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_best_path_count': '3'})
    assert neighbor_cmds(run_cmd, 'addpath') == ['neighbor 10.0.0.1 addpath-tx-best-selected 3',
                                                 'no neighbor 10.0.0.1 addpath-tx-all-paths']

    # A writer that sets the mode and removes the count in two updates leaves
    # the mode in place: the count's removal reissues it.
    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_paths': 'tx_all_paths', 'tx_add_best_path_count': '3'})
    hdlr['BGP_NEIGHBOR_AF']('BGP_NEIGHBOR_AF', key, {'tx_add_paths': 'tx_all_paths'})
    assert neighbor_cmds(run_cmd, 'addpath')[-2:] == ['no neighbor 10.0.0.1 addpath-tx-best-selected 3',
                                                      'neighbor 10.0.0.1 addpath-tx-all-paths']

    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP_AF']('BGP_PEER_GROUP_AF', 'default|PG1|ipv6_unicast', {'tx_add_best_path_count': '4'})
    assert neighbor_cmds(run_cmd, 'addpath') == ['neighbor PG1 addpath-tx-best-selected 4']

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_neighbor_graceful_restart(run_cmd):
    """graceful_restart_enable turns graceful restart on for a neighbor or a
    peer-group; false or its removal returns it to the global setting."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})

    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', {'asn': '300', 'graceful_restart_enable': 'true'})
    assert neighbor_cmds(run_cmd, 'graceful-restart') == ['neighbor PG1 graceful-restart']

    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', {'asn': '300', 'graceful_restart_enable': 'false'})
    assert neighbor_cmds(run_cmd, 'graceful-restart') == ['no neighbor PG1 graceful-restart']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR']('BGP_NEIGHBOR', 'default|10.0.0.1', {'asn': '200', 'graceful_restart_enable': 'true'})
    assert neighbor_cmds(run_cmd, 'graceful-restart') == ['neighbor 10.0.0.1 graceful-restart']

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_neighbor_password(run_cmd):
    """auth_password holds the password itself, which FRR takes as
    "neighbor X password <password>"."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})

    run_cmd.reset_mock()
    hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', {'asn': '300', 'auth_password': 's3cret'})
    assert neighbor_cmds(run_cmd, 'password') == ['neighbor PG1 password s3cret']

    run_cmd.reset_mock()
    hdlr['BGP_NEIGHBOR']('BGP_NEIGHBOR', 'default|10.0.0.1', {'asn': '200', 'auth_password': 's3cret'})
    assert neighbor_cmds(run_cmd, 'password') == ['neighbor 10.0.0.1 password s3cret']

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_peer_group_recreated_after_delete(run_cmd):
    """Deleting a peer-group forgets its fields, so creating it again with the
    same fields renders them again."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    daemon.config_db.serialize_key.side_effect = (
        lambda key: '|'.join(key) if isinstance(key, tuple) else key)
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})

    for _ in range(2):
        run_cmd.reset_mock()
        hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', {'peer_type': 'internal', 'tcp_mss': '1300'})
        assert neighbor_cmds(run_cmd, 'remote-as') == ['neighbor PG1 remote-as internal']
        assert neighbor_cmds(run_cmd, 'tcp-mss') == ['neighbor PG1 tcp-mss 1300']
        hdlr['BGP_PEER_GROUP']('BGP_PEER_GROUP', 'default|PG1', None)
    assert not any(k.startswith('BGP_PEER_GROUP') for k in daemon.table_data_cache)

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_route_map_tag(run_cmd):
    """set_tag renders as "set tag", and match_tag as "match tag" with a tag
    value or the one value of the TAG_SET it names, rendered again when the
    set changes."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    daemon.config_db.serialize_key.side_effect = (
        lambda key: '|'.join(key) if isinstance(key, tuple) else key)
    hdlr = {t: h for t, h in daemon.table_handler_list}

    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMT|10', {'route_operation': 'permit', 'set_tag': '77', 'match_tag': '100'})
    assert neighbor_cmds(run_cmd, 'set tag') == ['set tag 77']
    assert neighbor_cmds(run_cmd, 'match tag') == ['match tag 100']

    hdlr['TAG_SET']('TAG_SET', 'TS1', {'tag_value': ['300']})
    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMT|10', {'route_operation': 'permit', 'set_tag': '77', 'match_tag': 'TS1'})
    assert neighbor_cmds(run_cmd, 'match tag') == ['match tag 300']

    daemon.config_db.get_table.return_value = {('RMT', '10'): {'route_operation': 'permit', 'match_tag': 'TS1'}}
    run_cmd.reset_mock()
    hdlr['TAG_SET']('TAG_SET', 'TS1', {'tag_value': ['400']})
    assert neighbor_cmds(run_cmd, 'match tag') == ['match tag 400']

    run_cmd.reset_mock()
    hdlr['TAG_SET']('TAG_SET', 'TS1', {'tag_value': ['400', '500']})
    assert neighbor_cmds(run_cmd, 'match tag') == []

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_route_map_set_community_ref_additive(run_cmd):
    """set_community_ref renders the members of the community set it names,
    with "additive" when set_community_ref_additive is true, and clearing the
    flag renders the members alone."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    daemon.config_db.serialize_key.side_effect = (
        lambda key: '|'.join(key) if isinstance(key, tuple) else key)
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['COMMUNITY_SET']('COMMUNITY_SET', 'CS1', {'set_type': 'standard', 'match_action': 'any',
                                                   'community_member': ['65000:100', '65000:200']})

    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMC|10', {'route_operation': 'permit', 'set_community_ref': 'CS1',
                                              'set_community_ref_additive': 'true'})
    assert neighbor_cmds(run_cmd, 'set community') == ['set community 65000:100 65000:200 additive']

    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMC|10', {'route_operation': 'permit', 'set_community_ref': 'CS1'})
    assert neighbor_cmds(run_cmd, 'set community') == ['set community 65000:100 65000:200']

    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMC|10', {'route_operation': 'permit', 'set_community_ref': 'CS1',
                                              'set_community_ref_additive': 'false'})
    assert neighbor_cmds(run_cmd, 'set community') == ['set community 65000:100 65000:200']

    run_cmd.reset_mock()
    hdlr['ROUTE_MAP']('ROUTE_MAP', 'RMC|10', {'route_operation': 'permit'})
    assert neighbor_cmds(run_cmd, 'set community') == ['no set community 65000:100 65000:200']

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_static_route_bfd(run_cmd):
    """STATIC_ROUTE bfd, one element per next-hop, adds "bfd" to the route
    line of each next-hop it is true for, and turning it on replaces the line."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}

    run_cmd.reset_mock()
    hdlr['STATIC_ROUTE']('STATIC_ROUTE', 'default|10.61.0.0/16', {'nexthop': '10.0.0.1,10.0.0.2', 'bfd': 'true,false'})
    assert sorted(neighbor_cmds(run_cmd, 'ip route')) == ['ip route 10.61.0.0/16 10.0.0.1 bfd', 'ip route 10.61.0.0/16 10.0.0.2']

    run_cmd.reset_mock()
    hdlr['STATIC_ROUTE']('STATIC_ROUTE', 'default|10.61.0.0/16', {'nexthop': '10.0.0.1,10.0.0.2', 'bfd': 'true,true'})
    assert neighbor_cmds(run_cmd, 'ip route') == ['no ip route 10.61.0.0/16 10.0.0.2', 'ip route 10.61.0.0/16 10.0.0.2 bfd']

def aggregate_cmds(run_cmd):
    """The aggregate-address commands issued, with the spaces optional arguments
    leave collapsed."""
    cmds = []
    for call in run_cmd.call_args_list:
        last = ' '.join(call[0][1][-1].split())
        if 'aggregate-address' in last:
            cmds.append(last)
    return cmds

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_aggregate_address_route_map(run_cmd):
    """An aggregate is rendered in its family, and a change or removal of its
    route-map withdraws the aggregate and announces it again with the rest of
    its options."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['BGP_GLOBALS']('BGP_GLOBALS', 'default', {'local_asn': '100'})
    tbl = 'BGP_GLOBALS_AF_AGGREGATE_ADDR'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv4_unicast|10.10.0.0/16', {'NULL': 'NULL'})
    assert aggregate_cmds(run_cmd) == ['aggregate-address 10.10.0.0/16']
    assert run_cmd.call_args_list[-1][0][1][-3] == 'address-family ipv4 unicast'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv4_unicast|10.10.0.0/16', {'policy': 'AGG-V4'})
    assert aggregate_cmds(run_cmd)[-1] == 'aggregate-address 10.10.0.0/16 route-map AGG-V4'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv4_unicast|10.10.0.0/16', {'policy': 'AGG-V4B'})
    assert aggregate_cmds(run_cmd)[-1] == 'aggregate-address 10.10.0.0/16 route-map AGG-V4B'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv4_unicast|10.10.0.0/16', {'NULL': 'NULL'})
    assert aggregate_cmds(run_cmd)[-1] == 'aggregate-address 10.10.0.0/16'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv6_unicast|2001:db8::/32', {'policy': 'AGG-V6'})
    assert aggregate_cmds(run_cmd)[-1] == 'aggregate-address 2001:db8::/32 route-map AGG-V6'
    assert run_cmd.call_args_list[-1][0][1][-3] == 'address-family ipv6 unicast'

    run_cmd.reset_mock()
    hdlr[tbl](tbl, 'default|ipv6_unicast|2001:db8::/32', None)
    assert aggregate_cmds(run_cmd)[-1].startswith('no aggregate-address 2001:db8::/32')

@patch.dict('sys.modules', **mockmapping)
def test_route_map_and_prefix_list_daemons():
    """Route-map and prefix-list commands reach every daemon holding them, the
    daemons vtysh -b applies frr.conf to, so a change or a removal at runtime
    leaves no copy behind in one of them."""
    import threading
    from frrcfgd.frrcfgd import BgpdClientMgr
    mgr = BgpdClientMgr.__new__(BgpdClientMgr)
    mgr.lock = threading.Lock()
    proc = MagicMock(return_value=(True, ''))
    mgr._BgpdClientMgr__proc_command = proc
    for table, cmd, daemons in (
            ('ROUTE_MAP', 'no route-map RM1 permit 10', {'bgpd', 'ospfd', 'pimd', 'mgmtd'}),
            ('PREFIX', 'no ip prefix-list PS4 permit 10.0.0.0/8', {'zebra', 'bgpd', 'ospfd', 'pimd', 'vrrpd', 'mgmtd'}),
            ('PREFIX', 'no ipv6 prefix-list PS6 permit fc00::/16', {'zebra', 'bgpd', 'ospfd', 'pimd', 'vrrpd', 'mgmtd'})):
        proc.reset_mock()
        assert mgr.run_vtysh_command(table, ['vtysh', '-c', 'configure terminal', '-c', cmd], None)
        assert [c[0][0] for c in proc.call_args_list] == ['configure terminal', cmd, 'end']
        assert all(set(c[0][1]) == daemons for c in proc.call_args_list)

@patch.dict('sys.modules', **mockmapping)
@patch('frrcfgd.frrcfgd.g_run_command')
def test_ipv6_prefix_daemons(run_cmd):
    """An IPv6 prefix is applied and removed through the PREFIX daemons, as an
    IPv4 one is."""
    from frrcfgd.frrcfgd import BGPConfigDaemon
    daemon = BGPConfigDaemon()
    hdlr = {t: h for t, h in daemon.table_handler_list}
    hdlr['PREFIX_SET']('PREFIX_SET', 'PS6', {'mode': 'IPv6'})
    for data in ({'action': 'permit'}, None):
        run_cmd.reset_mock()
        hdlr['PREFIX']('PREFIX', 'PS6|fc00::/16|exact', data)
        assert [c[0][1][-1] for c in run_cmd.call_args_list] == \
            ['{}ipv6 prefix-list PS6 permit fc00::/16'.format('' if data else 'no ')]
        assert run_cmd.call_args_list[0][0][3] is None
