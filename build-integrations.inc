# Sourced by build.sh — edit here for temporary file patches and submodule cherry-picks.
# Do not patch the main repo via _add_patch (see _add_patch in build.sh).

# Temporary, GitLab issue 780: the Marvell Prestera SAI (MRVL_SAI_VERSION 1.18.1) is built
# against the SAI 1.18 headers, but sonic-sairedis now carries SAI v1.19.2
# (https://github.com/sonic-net/sonic-sairedis/pull/2152), in which sai_attribute_t grew from
# 48 to 64 bytes, so syncd cannot create the switch on Marvell. Marvell builds use the last
# SAI 1.18 headers until Marvell ships a SAI built for 1.19. Broadcom (XGS 16.0) is built for
# 1.19 and must keep them.
_MRVL_SAI_HEADERS=6dd73819

_marvell_build() {
  [ "${mach}" = armhf ] || { [ "${mach}" = aarch64 ] && [ "${opt_platform}" = marvell-prestera ]; }
}

# Check out SAI commit $1 in src/sonic-sairedis/SAI and record it in sonic-sairedis.
_sairedis_sai_pin() {
  echo "--------------------------------"
  echo "$prog: src/sonic-sairedis builds against SAI $1"
  pushd src/sonic-sairedis &>/dev/null
  _git_config_pipeline
  if [ ! -e SAI/.git ]; then
    echo "ERROR: src/sonic-sairedis/SAI is not checked out." >&2
    _log_patch_failure "SAI checkout" "src/sonic-sairedis/SAI" "" "" "$1"
  elif [ "$(git -C SAI rev-parse HEAD)" = "$(git -C SAI rev-parse --verify -q "$1^{commit}")" ]; then
    echo "SAI is already at $1. Skip!"
  elif git -C SAI checkout -q "$1" && git add SAI &&
       git commit -q --no-verify -m "NOKIA ${prog} builds against SAI $1 (Marvell SAI 1.18)"; then
    :
  else
    echo "ERROR: could not move src/sonic-sairedis/SAI to $1." >&2
    _log_patch_failure "SAI checkout" "src/sonic-sairedis/SAI" "" "" "$1"
    git -C SAI checkout -q "$(git rev-parse HEAD:SAI)" 2>/dev/null || true
    git reset -q HEAD SAI 2>/dev/null || true
  fi
  popd &>/dev/null || true
}

apply_submodule_integrations() {
  # Use this to cherry-pick PRs that have not yet been merged to github.
  # args for submodule cherry-picks here: <directory> <user> <https-url> <commit-id>
  echo "Apply submodule PRs"

  ############################################################################################################################
  #
  # IMPORTANT:  Please include the PR number info of the cherry-pick PR
  #   Example:
  #     # https://github.com/sonic-net/sonic-platform-daemons/pull/573
  #     _submodule_add src/sonic-platform-daemons mlok-nokia https://github.com/mlok-nokia/sonic-platform-daemons.git 70caabb
  #     _submodule_add src/sonic-platform-daemons sonic-platform-daemons https://github.com/sonic-net/sonic-platform-daemons pr/573
  #
  ############################################################################################################################

  #https://github.com/balanokia/sonic-swss-common/pull/vrrp
  _submodule_add src/sonic-swss-common bala_swss-common https://github.com/balanokia/sonic-swss-common ffdaaf5

  #https://github.com/balanokia/sonic-swss/pull/vrrp
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 3138ae3
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss c12e377
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 04fcfd7
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 732ed28
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 21dc6dd
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 53ba6b2
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss b43dfa8
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 1ad9c46
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 9bd9d5d
  _submodule_add src/sonic-swss bala_swss https://github.com/balanokia/sonic-swss 77f59a0

  #https://github.com/satyprak-nokia/sonic-swss/pull/stp
  _submodule_add src/sonic-swss satyprak_swss https://github.com/satyprak-nokia/sonic-swss f6fb4c1^..29a978d

  #https://github.com/vganesan-nokia/sonic-swss/tree/oc-routing
  _submodule_add src/sonic-swss github-vganesan-nokia-sonic-swss https://github.com/vganesan-nokia/sonic-swss.git 5ec4649^..983abe5

  #https://github.com/satyprak-nokia/sonic-stp/pull/stp
  # 7d59528 (root port election) is upstream as https://github.com/sonic-net/sonic-stp/pull/102
  _submodule_add src/sonic-stp satyprak_stp https://github.com/satyprak-nokia/sonic-stp e34e9d6^..c45fee7
  _submodule_add src/sonic-stp satyprak_stp https://github.com/satyprak-nokia/sonic-stp 706502f

  #https://github.com/balanokia/sonic-utilities/pull/vrrp
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities ebf36b0
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities 505da8f
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities c634d63
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities 0992d41
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities 05e2baa
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities 0b527aa
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities d7db2aa
  _submodule_add src/sonic-utilities bala_utilities https://github.com/balanokia/sonic-utilities 8e81e97

  #https://github.com/satyprak-nokia/sonic-utilities/pull/stp
  # 4c0f551 conflicts with sonic-utilities#4716 in tests/stp_test.py; applied as a rebased patch in apply_patch_files
  _submodule_add src/sonic-utilities satyprak_utilities https://github.com/satyprak-nokia/sonic-utilities ced8071^..4c0f551^

  # Complete LLDP config / show with OpenConfig 1.2.0 support
  _submodule_add src/sonic-utilities github-govi-nokia-sonic-utils https://github.com/govi-nokia/sonic-utilities.git e0b865ca
  # sonic-dbsyncd 344e62e7 conflicts with upstream sonic-dbsyncd#88; applied as a rebased patch in apply_patch_files
  # _submodule_add src/sonic-dbsyncd github-govi-nokia-sonic-dbsyncd https://github.com/govi-nokia/sonic-dbsyncd.git 344e62e7
  _submodule_add src/sonic-mgmt-framework github-govi-nokia-sonic-mgmt-framework https://github.com/govi-nokia/sonic-mgmt-framework.git a7fc0f89

  # Added PR 23380 for LACP counters. Replace with actual PR once updated
  _submodule_add src/sonic-swss github-varunamayya1-sonic-swss https://github.com/varunamayya1/sonic-swss.git 43f8a373
  _submodule_add src/sonic-utilities github-varunamayya1-sonic-utils https://github.com/varunamayya1/sonic-utilities.git 1a3f0818

  # Added lacp-mode and lacp fallback-timeout support
  # Added dynamic updation of lacp-mode, interval, fallback, fallback-timeout, min-links
  _submodule_add src/sonic-swss github-varunamayya1-sonic-swss https://github.com/varunamayya1/sonic-swss.git 1bb3b3b1
  _submodule_add src/sonic-utilities github-varunamayya1-sonic-utils https://github.com/varunamayya1/sonic-utilities.git 218e7d90
  # Added LACP CLI for dynamic updates of parameters min-links, fallback, fallback-timeout, lacp-mode and fast-rate
  _submodule_add src/sonic-swss github-varunamayya1-sonic-swss https://github.com/varunamayya1/sonic-swss.git 44ef9294
  # 824804e0 conflicts with sonic-utilities doc/Command-Reference.md; applied as a rebased patch in apply_patch_files
  # _submodule_add src/sonic-utilities github-varunamayya1-sonic-utils https://github.com/varunamayya1/sonic-utilities.git 824804e0

  #Added domainname command
  _submodule_add src/sonic-utilities github-varunamayya1-sonic-utils https://github.com/varunamayya1/sonic-utilities.git e378628b

  #Added SAI_PORT_STAT_ETHER_STATS_CRC_ALIGN_ERRORS in port_stat_ids
  _submodule_add src/sonic-swss shivangi_swss https://github.com/shivjain-nokia/sonic-swss.git ef399dcb

  #[intfmgr] Publish correct IPv6 address scope in APPL INTF_TABLE
  _submodule_add src/sonic-swss shivangi_swss https://github.com/shivjain-nokia/sonic-swss.git 23684c74

  #[intfmgrd] Source STATE_DB interface addresses from netlink, including kernel link-local
  _submodule_add src/sonic-swss shivangi_swss https://github.com/shivjain-nokia/sonic-swss.git 9f1c886b

  # Temporary, GitLab issue 780: SAI 1.18 headers for the Marvell SAI (see _MRVL_SAI_HEADERS).
  if _marvell_build; then
    _sairedis_sai_pin "$_MRVL_SAI_HEADERS"
  fi
}

apply_patch_files() {

    # IMPORTANT: When add any patch, please mention the PR number.

    echo "Apply patch files"
    # https://github.com/sonic-net/sonic-swss/pull/3269
    # [POC] verify route performance issue #3269
    # _add_patch src/sonic-swss ../../fix34kroute.patch
    # _add_patch src/sonic-utilities ../../utils_pr4012.patch

    # Interface creation before BGP
    _add_patch src/sonic-utilities ../../utilities-gcu-patch-sorter-test-success.patch

    # https://github.com/satyprak-nokia/sonic-utilities/commit/4c0f551 rebased onto sonic-utilities#4716.
    # It also seeds the two #4716 tests that create an MST instance with the STP_MST_INST key
    # this STP branch uses ("<instance>", not "MST_INSTANCE|<instance>").
    _add_patch src/sonic-utilities ../../sonic_utilities_stp_mst_port_priority.patch

    # https://github.com/varunamayya1/sonic-utilities/commit/824804e0 rebased onto the current doc/Command-Reference.md
    _add_patch src/sonic-utilities ../../sonic_utilities_portchannel_lacp_update.patch

    # Temporary, GitLab issue 780: undo the parts of sonic-sairedis PR 2152 that need the SAI
    # 1.19 headers (the FW_LIST unit tests and the new switch notification members), which the
    # SAI 1.18 headers used on Marvell do not have (see _MRVL_SAI_HEADERS).
    if _marvell_build; then
      _add_patch src/sonic-sairedis ../../sonic_sairedis_sai_1.18_unittest.patch
      _add_patch src/sonic-sairedis ../../sonic_sairedis_sai_1.18_notifications.patch
    fi

    # Add support to set TC for Acl rule
    _add_patch src/sonic-swss ../../sonic_swss_acl_set_tc.patch

    # Complete LLDP config / show with OpenConfig 1.2.0 support
    # https://github.com/govi-nokia/sonic-dbsyncd/commit/344e62e7 rebased onto sonic-dbsyncd#88
    _add_patch src/sonic-dbsyncd ../../sonic-dbsyncd-lldp-openconfig.patch

    # Add support to set DSCP for Acl rule (OpenConfig QoS classifier remark set-dscp). Applies on top of
    # sonic_swss_acl_set_tc.patch. GitLab issue 763.
    _add_patch src/sonic-swss ../../sonic_swss_acl_set_dscp.patch

    # Apply an update of a CONFIG_DB ACL_TABLE_TYPE rather than keep the first definition, so a
    # widened OpenConfig QoS classifier table type reaches new tables. Applies on top of
    # sonic_swss_acl_set_dscp.patch. GitLab issues 787, 788 and 789.
    _add_patch src/sonic-swss ../../sonic_swss_acl_table_type_update.patch

    # Apply a queue's scheduler to the queue when its scheduler group holds every queue of the port
    # (Vanguard XGS hierarchy), so STRICT and DWRR take effect per queue. GitLab issues 761 and 767.
    _add_patch src/sonic-swss ../../sonic_swss_qos_queue_scheduler.patch

    # Set the QoS maps of a PORT_QOS_MAP LAG or VLAN key on the member ports, following
    # membership changes, and accept VLAN as an ACL table type bind point, so OpenConfig QoS
    # classification and policing work on LAG and IRB interfaces. Applies on top of
    # sonic_swss_qos_queue_scheduler.patch.
    _add_patch src/sonic-swss ../../sonic_swss_qos_lag_vlan.patch

}
