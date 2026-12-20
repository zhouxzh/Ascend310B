#!/usr/bin/env bash
# ROSBoard display-only add-on for an existing stationary perception session.
set -e
cd "$(dirname -- "$0")/../../.."
if test "$#" -ne 1; then echo "Pass the existing static session directory"; exit 1; fi
d="$1"
case "$d" in docs/evidence/8T/driver/nav/*) ;; *) echo "Invalid evidence path"; exit 1;; esac
test -d "$d" && test -f "$d/bridge.pid" || { echo "Start semantic_static_start.sh first"; exit 1; }
root="$PWD"
repo="$root/ros2/external/rosboard"
deps="$root/ros2/external/rosboard_deps"
revision=4407d8e629e35e26547bbf8f9f62bb29e7606614
mkdir -p "$root/ros2/external"
if test ! -d "$repo/.git"; then
    git clone https://github.com/dheera/rosboard.git "$repo"
    git -C "$repo" checkout --detach "$revision"
fi
test "$(git -C "$repo" rev-parse HEAD)" = "$revision" || { echo "Unexpected ROSBoard revision"; exit 1; }
if ! PYTHONPATH="$deps" /usr/bin/python3 -c 'import tornado; assert tornado.version == "6.4.2"' >/dev/null 2>&1; then
    /usr/bin/python3 -m pip install --disable-pip-version-check --no-deps --target "$deps" tornado==6.4.2 -i https://pypi.tuna.tsinghua.edu.cn/simple
fi
cp ros2/src/ascend_r550_navigation/rosboard_semantic_viewer.js "$repo/rosboard/html/js/viewers/SemanticMarkerViewer.js"
cp ros2/src/ascend_r550_navigation/rosboard_dashboard.css "$repo/rosboard/html/css/r550-dashboard.css"
/usr/bin/python3 - "$repo" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1])/"rosboard"
p=root/"html/js/index.js"
s=p.read_text()
anchor='importJsOnce("js/viewers/GenericViewer.js");'
addon='importJsOnce("js/viewers/SemanticMarkerViewer.js");'
if addon not in s:
    assert s.count(anchor)==1
    s=s.replace(anchor,addon+"\n"+anchor)
old='    let card = newCard();'
new='    let card = newCard().attr("data-r550-topic", topicName);'
if new not in s:
    assert s.count(old)==1
    s=s.replace(old,new)
old='      subscriptions[topicName].viewer = new viewer(card, topicName, topicType);'
new=old+'''
      const instance = subscriptions[topicName].viewer;
      if (topicName === "/perception/semantic_points" && instance.updatePerspective) {
        instance.cam_r = 9;
        instance.cam_offset_x = 1.5;
        instance.cam_offset_z = 0.7;
        instance.updatePerspective();
      }
      if (topicName === "/scan" && instance.zoom) instance.zoom(2);
'''
if 'const instance = subscriptions[topicName].viewer;' not in s:
    assert s.count(old)==1
    s=s.replace(old,new)
pfx='if (topicName === "/perception/semantic_points" && instance.updatePerspective) {'
target='if (["/perception/semantic_points", "/perception/depth_points"].includes(topicName) && instance.updatePerspective) {'
s=s.replace(pfx,target)
p.write_text(s)
p=root/"html/index.html"
s=p.read_text()
anchor='        <link href="css/index.css" media="all" rel="stylesheet" type="text/css">'
addon='        <link href="css/r550-dashboard.css" rel="stylesheet">'
if addon not in s:
    assert s.count(anchor)==1
    p.write_text(s.replace(anchor,anchor+"\n"+addon))
p=root/"rosboard.py"
s=p.read_text()
old="self.tornado_application.listen(self.port)"
new='self.tornado_application.listen(self.port, address="127.0.0.1")'
if new not in s:
    assert s.count(old)==1
    p.write_text(s.replace(old,new))
PY
for name in rosboard_adapter rosboard; do
    if test -f "$d/$name.pid" && kill -0 "$(cat "$d/$name.pid")" 2>/dev/null; then
        echo "$name already running"; exit 1
    fi
done
alignment=()
if test -f "$d/live_slam.pid" && kill -0 "$(cat "$d/live_slam.pid")" 2>/dev/null; then
    alignment=(--live-map)
elif test -f "$d/slam_alignment.json"; then
    alignment=(--alignment "$d/slam_alignment.json")
fi
nohup bash -c 'source /opt/ros/humble/setup.bash; export PYTHONNOUSERSITE=1; exec /usr/bin/python3 -u ros2/src/ascend_r550_navigation/rosboard_semantic_adapter.py "$@"' adapter "${alignment[@]}" > "$d/rosboard_adapter.log" 2>&1 < /dev/null &
echo "$!" > "$d/rosboard_adapter.pid"
nohup bash -c 'cd "$1"; source /opt/ros/humble/setup.bash; export PYTHONPATH="$2:$PYTHONPATH"; export PYTHONNOUSERSITE=1; exec /usr/bin/python3 -u run' rosboard "$repo" "$deps" > "$d/rosboard.log" 2>&1 < /dev/null &
echo "$!" > "$d/rosboard.pid"
echo "ROSBoard listens on 127.0.0.1:8888; forward through SSH for viewing."
