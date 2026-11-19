from signals_hardware.catalog.pareto import RSL_COMPONENT_KW, FRONT, nondominated, point


def test_half_kilowatt_is_only_the_rack_unit() -> None:
    for racks in (1, 2, 3):
        item = point(racks)
        assert item.rsl_kw == round(RSL_COMPONENT_KW * racks, 2)
        assert item.hbom_kw > item.rsl_kw
        assert item.hvac_kw == round(item.hbom_kw + item.rsl_kw, 2)


def test_cpu_complement_shares_the_liqid_rack() -> None:
    from signals_hardware.catalog.pareto import RACK_U, cpu_complement_u, liqid_u, shared_rack_u

    assert liqid_u(30) == 14
    assert liqid_u(4) == 6
    assert liqid_u(20) == 10
    assert cpu_complement_u() == 12
    assert cpu_complement_u(flow=True) == 15
    assert shared_rack_u(30) == 26
    assert shared_rack_u(30, flow=True) == 29
    assert shared_rack_u(30, flow=True) <= RACK_U


def test_storage_paths_keep_their_own_hvac() -> None:
    from signals_hardware.catalog.storage import STANDARD, VAST, externality_kw, hvac_for, occupied_u

    item = point(2)
    assert externality_kw(2, STANDARD) == item.rsl_kw
    assert hvac_for(item.hbom_kw, 2, STANDARD) == item.hvac_kw
    assert externality_kw(2, VAST) == round(item.rsl_kw + 0.85, 2)
    assert hvac_for(item.hbom_kw, 2, VAST) == round(item.hvac_kw + 0.85, 2)
    assert occupied_u(30) == 26
    assert occupied_u(30, storage=VAST) == 27
    assert occupied_u(30, flow=True, storage=VAST) == 30


def test_front_is_pareto_optimal() -> None:
    assert nondominated()
    assert [item.hbom_kw for item in FRONT] == [2.4, 5.4, 10.35]
    assert "800 W" in FRONT[0].lines[0]
    assert "3000 W" in FRONT[1].lines[1]
    assert "4.95 kW" in FRONT[2].lines[2]
