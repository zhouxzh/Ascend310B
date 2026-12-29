#!/bin/sh
set -eu

cd "$1"
release=$2
digest=$3
case "$release" in
    ''|*[!a-zA-Z0-9-]*) exit 1 ;;
esac
next="releases/$release"
archive="releases/.incoming-$release.tar.gz"

mkdir -p releases
trap 'rm -f -- "$archive" ".next-$release"' EXIT
cat > "$archive"
printf '%s  %s\n' "$digest" "$archive" | sha256sum -c -

# 检查旧版本、存档资源和切换入口在同一把锁下完成。
exec 9>.publish.lock
flock -x 9
test ! -e current || test -L current
mkdir "$next"
tar -xzf "$archive" -C "$next"
test -s "$next/index.html"

retain_assets() {
    release_dir=$1
    asset_dir=$2
    fingerprint=$3
    allow_legacy_conflicts=${4:-no}
    source="$release_dir/$asset_dir"
    target="retained-assets/$asset_dir"
    [ -d "$source" ] || return 0
    mkdir -p "$target"
    find -H "$source" -regextype posix-extended -maxdepth 1 -type f \
        -regex ".*/[^/]+$fingerprint\.(css|js|mjs|avif|gif|ico|jpe?g|png|svg|webp|eot|otf|ttf|woff2?|wasm)" \
        -exec sh -ec '
            target=$1
            allow_legacy_conflicts=$2
            shift 2
            for asset do
                retained="$target/${asset##*/}"
                if [ -e "$retained" ]; then
                    [ "$allow_legacy_conflicts" = yes ] || cmp -s -- "$asset" "$retained" || {
                        printf "版本化资源内容冲突：%s\n" "$retained" >&2
                        exit 1
                    }
                else
                    ln -- "$asset" "$retained"
                fi
            done
        ' sh "$target" "$allow_legacy_conflicts" {} +
}

retain_release() {
    retain_assets "$1" assets '-[A-Za-z0-9_-]{8}'
    retain_assets "$1" presentation/assets '__[a-f0-9]{16}'
    # 旧课件按源路径命名，重复 URL 优先保留启用时正在使用的内容。
    retain_assets "$1" presentation/assets '__[a-f0-9]{10}' yes
}

retain_release current
retain_release "$next"
# 首次启用时补齐服务器上仍保留的旧发布版本。
mkdir -p retained-assets
if [ ! -e retained-assets/.initialized ]; then
    for previous in releases/*; do
        [ "$previous" != "$next" ] && [ ! -L "$previous" ] && [ -s "$previous/index.html" ] || continue
        retain_release "$previous"
    done
    touch retained-assets/.initialized
fi

ln -s "$next" ".next-$release"
mv -Tf ".next-$release" current
