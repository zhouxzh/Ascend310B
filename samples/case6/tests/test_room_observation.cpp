#include "../ros2/src/ascend_r550_navigation/room_observation.hpp"
#include <cassert>
#include <vector>

struct Point { double x=0, y=0; };
struct Pose { Point position; struct { double z=0, w=1; } orientation; };
struct Frontier { Point centroid, middle; };
struct Grid {
  unsigned char cells[101][101]{};
  double getResolution() const { return .04; }
  unsigned getSizeInCellsX() const { return 101; }
  unsigned getSizeInCellsY() const { return 101; }
  bool worldToMap(double x, double y, unsigned &u, unsigned &v) const {
    const long i=50+std::lround(x/.04), j=50+std::lround(y/.04);
    if (i<0 || j<0 || i>100 || j>100) return false;
    u=i; v=j; return true;
  }
  void mapToWorld(unsigned u,unsigned v,double &x,double &y) const {
    x=(int(u)-50)*.04; y=(int(v)-50)*.04;
  }
  unsigned char getCost(unsigned u,unsigned v) const {
    assert(u<101 && v<101);
    return cells[u][v];
  }
};

int main() {
  Grid grid;
  Pose pose;
  Point out;
  std::vector<Frontier> goals = {{{-1.4,0},{}},{{1.4,0},{}}};
  auto pick = [&](bool skip_front=false) {
    return room_observation::select(grid,pose,goals,out,
        [=](Point p){return skip_front && p.x>0;}) - goals.begin();
  };
  assert(pick()==0);
  grid.cells[39][55]=254;  // rear left near (-.44,+.20)
  assert(pick()==1 && out.x>0);
  assert(pick(true)==0);  // preserve remaining candidates
  grid.cells[39][55]=255;
  assert(pick()==0);  // unknown does not imply a confirmed obstacle
  grid.cells[39][55]=0;
  grid.cells[61][55]=254;
  std::reverse(goals.begin(),goals.end());
  assert(pick()==1 && out.x<0);
  grid.cells[61][55]=0;
  pose.orientation.z=pose.orientation.w=std::sqrt(.5);
  grid.cells[50][61]=254;
  goals={{{0,1.4},{}},{{0,-1.4},{}}};
  assert(pick()==1 && out.y<0);
  grid=Grid{};
  goals={{{0,0},{1.4,0}}};
  assert(pick()==0 && out.x>0);  // centroid coincides with axle
  grid.cells[85][50]=255;
  assert(pick()==0 && out.x<1.1);  // step back into known space
  for(auto &row:grid.cells) for(auto &cell:row) cell=255;
  assert(pick()==1);  // no unchecked centroid fallback
  pose.position.x=4;
  assert(pick()==1);
}
