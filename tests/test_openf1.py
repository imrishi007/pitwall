from pitwall.openf1 import unsafe_intervals

def test_sector_yellow_has_clear_boundary_and_blue_is_not_yellow():
    controls=[
        {'date':'2024-01-01T00:00:00Z','scope':'Sector','sector':2,'flag':'YELLOW'},
        {'date':'2024-01-01T00:00:05Z','scope':'Driver','driver_number':1,'flag':'BLUE'},
        {'date':'2024-01-01T00:00:10Z','scope':'Sector','sector':2,'flag':'CLEAR'},
    ]
    intervals=unsafe_intervals(controls,2000000000)
    assert len(intervals)==1
    assert intervals[0][1]-intervals[0][0]==10
