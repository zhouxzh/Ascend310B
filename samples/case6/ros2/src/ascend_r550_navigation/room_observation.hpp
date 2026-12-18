#pragma once

#include <algorithm>
#include <cmath>

// Rank observation poses only. Nav2 still validates the complete path and
// the driver independently checks each scan. All dimensions are metres.
namespace room_observation {
constexpr double clearance = .35;
constexpr double end_zone = .45;
constexpr double half_width = .245;

template<class Grid, class Pose, class List, class Point, class Excluded>
auto select(Grid &grid, const Pose &pose, List &frontiers, Point &out, Excluded excluded)
    -> decltype(frontiers.begin()) {
  const double step = grid.getResolution();
  unsigned cx, cy;
  const auto &p = pose.position;
  if (!(step > 0) || !grid.worldToMap(p.x, p.y, cx, cy)) return frontiers.end();
  const double c = 1 - 2 * pose.orientation.z * pose.orientation.z;
  const double s = 2 * pose.orientation.w * pose.orientation.z;
  auto along = [&](double x, double y) { return c*(x-p.x) + s*(y-p.y); };
  bool front = false, rear = false;
  const int range = int(std::ceil(std::hypot(end_zone, half_width) / step)) + 1;
  for (int i = -range; i <= range; ++i) {
    for (int j = -range; j <= range; ++j) {
      const int u = int(cx)+i, v = int(cy)+j;
      if (u < 0 || v < 0 || unsigned(u) >= grid.getSizeInCellsX() ||
          unsigned(v) >= grid.getSizeInCellsY()) continue;
      const auto cost = grid.getCost(u,v);
      if (cost == 0 || cost == 255) continue;  // Unknown is not a confirmed obstacle.
      double x,y;
      grid.mapToWorld(u,v,x,y);
      const double dx = along(x,y), dy = -s*(x-p.x) + c*(y-p.y);
      if (std::abs(dy) > half_width + step/2 || std::abs(dx) > end_zone + step/2) continue;
      if (dx >= 0) front = true;
      else rear = true;
    }
  }

  const int r = int(std::ceil(clearance / step));
  auto free = [&](double x, double y) {
    unsigned u,v;
    if (!grid.worldToMap(x,y,u,v) || u < unsigned(r) || v < unsigned(r) ||
        u+r >= grid.getSizeInCellsX() || v+r >= grid.getSizeInCellsY()) return false;
    for (int i = -r; i <= r; ++i)
      for (int j = -r; j <= r; ++j)
        if (i*i+j*j <= r*r && grid.getCost(u+i,v+j) != 0) return false;
    return true;
  };
  // For a concave frontier its centroid may lie behind a wall. Try its
  // nearest boundary cell too. Never fall back to an unchecked centroid.
  auto observe = [&](const Point &target, Point &result) {
    const double dx = p.x-target.x, dy = p.y-target.y;
    const double length = std::hypot(dx,dy);
    if (!std::isfinite(length)) return false;
    for (double d = 0; d < length-clearance; d += step) {
      const double x = target.x + dx*d/length, y = target.y + dy*d/length;
      if (!free(x,y)) continue;
      result = target;
      result.x = x;
      result.y = y;
      return true;
    }
    return false;
  };
  auto fallback = frontiers.end();
  for (auto f = frontiers.begin(); f != frontiers.end(); ++f) {
    if (excluded(f->centroid)) continue;
    Point candidate{};
    if (!observe(f->centroid,candidate) && !observe(f->middle,candidate)) continue;
    // Keep upstream order within each group. A blocked end is a preference,
    // not a veto: a curved path may leave from the opposite end.
    if (front == rear || along(candidate.x,candidate.y)*(rear ? 1 : -1) > 0) {
      out = candidate;
      return f;
    }
    if (fallback == frontiers.end()) {
      fallback = f;
      out = candidate;
    }
  }
  return fallback;
}
}  // namespace room_observation
