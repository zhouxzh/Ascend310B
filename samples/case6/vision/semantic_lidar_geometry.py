# Derived from RWTHVision/2D_lidar_person_detection (GPL-3.0).
# Preserve the benchmark cutout and NMS contracts; NumPy-only execution.
import math
import numpy as np
_clip = np.clip

def rphi_to_xy(r, phi):
    return r * np.cos(phi), r * np.sin(phi)

def canonical_to_global(scan_r, scan_phi, dx, dy):
    tmp_y = scan_r + dy
    tmp_phi = np.arctan2(
        dx, tmp_y
    )  # dx first is correct due to problem geometry dx -> y axis and vice versa.
    dets_phi = tmp_phi + scan_phi
    dets_r = tmp_y / np.cos(tmp_phi)
    return dets_r, dets_phi


def canonical_to_global_xy(scan_r, scan_phi, dx, dy):
    distance, angle = canonical_to_global(scan_r, scan_phi, dx, dy)
    return rphi_to_xy(distance, angle)

def scans_to_cutout(
    scans,
    scan_phi,
    stride=1,
    centered=True,
    fixed=False,
    window_width=1.66,
    window_depth=1.0,
    num_cutout_pts=48,
    padding_val=29.99,
    area_mode=False,
):
    # assert fixed
    # assert (
    #     np.sum((scan_phi[1:] - scan_phi[:-1]) <= 0) == 0
    # ), "scan_phi must be in ascending order"

    # assert (
    #     np.sum(scan_phi + scan_phi[::-1]) < 1e-5
    # ), "scan_phi must be symetric and centered around 0"

    num_scans, num_pts = scans.shape

    # size (width) of the window
    dists = (
        scans[:, ::stride]
        if fixed
        else np.tile(scans[-1, ::stride], num_scans).reshape(num_scans, -1)
    )
    half_alpha = np.arctan(0.5 * window_width / np.maximum(dists, 1e-2))

    # cutout indices
    delta_alpha = 2.0 * half_alpha / (num_cutout_pts - 1)
    ang_ct = (
        scan_phi[::stride]
        - half_alpha
        + np.arange(num_cutout_pts).reshape(num_cutout_pts, 1, 1) * delta_alpha
    )
    ang_ct = (ang_ct + np.pi) % (2.0 * np.pi) - np.pi  # warp angle
    inds_ct = (ang_ct - scan_phi[0]) / (scan_phi[1] - scan_phi[0])
    outbound_mask = np.logical_or(inds_ct < 0, inds_ct > num_pts - 1)

    # cutout (linear interp)
    inds_ct_low = _clip(np.floor(inds_ct), 0, num_pts - 1).astype(int)
    inds_ct_high = _clip(inds_ct_low + 1, 0, num_pts - 1).astype(int)
    inds_ct_ratio = _clip(inds_ct - inds_ct_low, 0.0, 1.0)
    inds_offset = (
        np.arange(num_scans).reshape(1, num_scans, 1) * num_pts
    )  # because np.take flattens array
    ct_low = np.take(scans, inds_ct_low + inds_offset)
    ct_high = np.take(scans, inds_ct_high + inds_offset)
    ct = ct_low + inds_ct_ratio * (ct_high - ct_low)

    # use area sampling for down-sampling (close points)
    if area_mode:
        num_pts_in_window = inds_ct[-1] - inds_ct[0]
        area_mask = num_pts_in_window > num_cutout_pts
        if np.sum(area_mask) > 0:
            # sample the window with more points than the actual number of points
            s_area = int(math.ceil(np.max(num_pts_in_window) / num_cutout_pts))
            num_ct_pts_area = s_area * num_cutout_pts
            half_area = half_alpha[area_mask]
            centers_area = np.broadcast_to(scan_phi[::stride], dists.shape)[area_mask]
            delta_alpha_area = 2.0 * half_area / (num_ct_pts_area - 1)
            ang_ct_area = (
                centers_area
                - half_area
                + np.arange(num_ct_pts_area).reshape(num_ct_pts_area, 1)
                * delta_alpha_area
            )
            ang_ct_area = (ang_ct_area + np.pi) % (2.0 * np.pi) - np.pi  # warp angle
            inds_ct_area = (ang_ct_area - scan_phi[0]) / (scan_phi[1] - scan_phi[0])
            inds_ct_area = np.rint(_clip(inds_ct_area, 0, num_pts - 1)).astype(np.int32)
            area_offsets = np.broadcast_to(inds_offset[0], dists.shape)[area_mask]
            ct_area = np.take(scans, inds_ct_area + area_offsets)
            ct_area = ct_area.reshape(
                num_cutout_pts, s_area, -1
            ).mean(axis=1)
            ct[:, area_mask] = ct_area

    # normalize cutout
    ct[outbound_mask] = padding_val
    ct = _clip(ct, dists - window_depth, dists + window_depth)
    if centered:
        ct = ct - dists
        ct = ct / window_depth

    return np.ascontiguousarray(
        ct.transpose((2, 1, 0)), dtype=np.float32
    )

def nms_predicted_center(
    scan_grid, phi_grid, pred_cls, pred_reg, pred_reg_prev=None, min_dist=0.5
):
    assert len(pred_cls.shape) == 1

    pred_r, pred_phi = canonical_to_global(
        scan_grid, phi_grid, pred_reg[:, 0], pred_reg[:, 1]
    )
    pred_xs, pred_ys = rphi_to_xy(pred_r, pred_phi)

    # sort prediction with descending confidence
    sort_inds = np.argsort(pred_cls)[::-1]
    pred_xs, pred_ys = pred_xs[sort_inds], pred_ys[sort_inds]
    pred_cls = pred_cls[sort_inds]

    num_pts = len(scan_grid)

    # nms
    keep = np.ones(num_pts, dtype=np.bool_)
    instance_mask = np.zeros(num_pts, dtype=np.int32)
    instance_id = 1
    for i in range(num_pts):
        if not keep[i]:
            continue

        # Only retained centers need a distance row. Preserve the original
        # sort and suppression order while avoiding an N×N distance matrix.
        dup_inds = np.sqrt(np.square(pred_xs[i]-pred_xs) +
                           np.square(pred_ys[i]-pred_ys)) < min_dist
        keep[dup_inds] = False
        keep[i] = True
        instance_mask[sort_inds[dup_inds]] = instance_id
        instance_id += 1

    det_xys = np.stack((pred_xs, pred_ys), axis=1)[keep]
    det_cls = pred_cls[keep]

    if pred_reg_prev is None:
        return det_xys, det_cls, instance_mask

    # process previous frame using nms result from the current frame
    pred_xs_prev, pred_ys_prev = canonical_to_global_xy(
        scan_grid, phi_grid, pred_reg_prev[:, 0], pred_reg_prev[:, 1]
    )
    pred_xs_prev, pred_ys_prev = pred_xs_prev[sort_inds], pred_ys_prev[sort_inds]
    det_xys_prev = np.stack((pred_xs_prev, pred_ys_prev), axis=1)[keep]

    return det_xys, det_xys_prev, det_cls, instance_mask
