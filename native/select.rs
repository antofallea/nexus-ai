//! Stable first minimum over feasible (loss, quality, cost, latency) rows.
//! NaN, infinity and negative sentinels must never win.
#[no_mangle]
pub unsafe extern "C" fn select_route(
    data: *const f64,
    n: usize,
    floor: f64,
    budget: f64,
    deadline: f64,
) -> i32 {
    if n == 0 || n > 64 || data.is_null() {
        return -1;
    }
    let rows = unsafe { std::slice::from_raw_parts(data, 4 * n) };
    let mut best = f64::INFINITY;
    let mut index = -1;
    for (i, r) in rows.chunks_exact(4).enumerate() {
        if r.iter().all(|v| v.is_finite() && *v >= 0.)
            && r[1] >= floor
            && r[2] <= budget
            && r[3] <= deadline
            && r[0] < best
        {
            best = r[0];
            index = i as i32;
        }
    }
    index
}

#[test]
fn respects_limits_and_ties() {
    let rows = [0.1, 0.3, 1., 2., 0.4, 0.9, 1., 3., 0.4, 0.9, 1., 3.];
    unsafe {
        assert_eq!(select_route(rows.as_ptr(), 3, 0.8, 1., 3.), 1);
        assert_eq!(select_route(rows.as_ptr(), 3, 0.8, 1., 2.), -1);
        assert_eq!(select_route(rows.as_ptr(), 3, 0.8, 0., 4.), -1);
    }
}
