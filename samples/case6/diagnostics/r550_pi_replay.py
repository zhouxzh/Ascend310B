"""离线回放已核对的轮趣 GMR 增量 PI 函数。需要 GCC，不连接车辆。"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile


VERSIONS = {
    "73edb707afe0724d17d38963816a9d8a69c42a5be028b9f6acbe349104e04993":
        (1, .177, [(501, 520)]),
    "e7b578c913104e3622bb8f16e4391d65b3fdfa10007b4f03fc98649b407f1910":
        (2, .160, [(15, 22), (522, 606), (1146, 1219)]),
}

HEADER = """
#include <stdlib.h>
#include <stdio.h>
typedef unsigned char u8;
typedef unsigned short u16;
enum {Diff_Car,Akm_Car,Tank_Car,Omni_Car};
int Car_Mode=Diff_Car;
float Velocity_KP,Velocity_KI;
struct {float Target; int Motor_Pwm;} MOTOR_A,MOTOR_B,MOTOR_C,MOTOR_D;
struct {struct {int y,z;} accel;} imu={{0,16384}};
#define int_abs abs
"""

MAIN = r"""
// Zero encoder feedback is an artificial input, not a motor model.
static int tick(float ref) {
    MOTOR_A.Target=-ref;
    MOTOR_B.Target=ref;
    MOTOR_A.Motor_Pwm=Incremental_PI_A(0,-ref);
    MOTOR_B.Motor_Pwm=Incremental_PI_B(0,ref);
#if REV==2
    MOTOR_C.Motor_Pwm=Incremental_PI_C(0,0);
    MOTOR_D.Motor_Pwm=Incremental_PI_D(0,0);
    auto_pwm_clear();
#endif
    return MOTOR_B.Motor_Pwm;
}
int main(int argc, char **argv) {
    if (argc!=4 && argc!=5) return 2;
    Velocity_KP=atoi(argv[1]);
    Velocity_KI=atoi(argv[2]);
    int threshold=atoi(argv[3]), n=0, pwm=0;
    if (argc==5) {
        int wait=atoi(argv[4]);
        for(int i=0; i<threshold; ++i) tick(RATE*TRACK/2);
        for(int i=0; i<wait; ++i) pwm=tick(0);
        printf("%d,%d,",pwm,tick(RATE*TRACK/2));
        n=1;
        while(MOTOR_B.Motor_Pwm<3000 && n<2000) {
            tick(RATE*TRACK/2);
            ++n;
        }
        if(MOTOR_B.Motor_Pwm<3000) puts("NA");
        else printf("%d\n",n);
        return 0;
    }
    while(n < (threshold ? 2000 : TICKS)) {
        pwm=tick(RATE*TRACK/2);
        ++n;
        if(threshold && pwm>=threshold) break;
    }
    if(threshold && pwm<threshold) puts("NA,NA,NA");
    else printf("%d,%d,%d\n",n,pwm,tick(0));
    return 0;
}
"""


def source(archive):
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        version = VERSIONS.get(digest.hexdigest())
        if version is None:
            raise ValueError(f"源码包 SHA-256 未通过核对，未编译 {archive.name}")
        rev, track, spans = version
        with ZipFile(stream) as z:
            name, = [n for n in z.namelist() if n.endswith("/BALANCE/balance.c")]
            lines = z.read(name).decode("gbk", "ignore").splitlines()
    functions = "\n".join(line.split("//")[0] for a, b in spans for line in lines[a-1:b])
    return rev, HEADER + f"#define REV {rev}\n#define TRACK {track}f\n" + functions + "\n" + MAIN


def replay(archive, gains, restart=False, rate=.4, ticks=306):
    rev, code = source(archive)
    root = Path(__file__).resolve().parents[3] / "tmp" / "r550-pi-replay"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        exe = Path(folder) / "replay"
        subprocess.run(["gcc", "-std=c99", "-O0", f"-DRATE={rate}f",f"-DTICKS={ticks}",
                        "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True, timeout=30, cwd=folder)
        for kp, ki in gains:
            # Fresh process for every trial so static PI state cannot leak across trials.
            if restart:
                for on in (223, 306):
                    for wait in (1, 250, 500, 1000, 2000, 3000, 3500, 6000):
                        fields = subprocess.check_output(
                            [exe, str(kp), str(ki), str(on), str(wait)], text=True, timeout=5
                        ).strip()
                        print(f"{rev}.0,{kp},{ki},{on},{wait},{fields}")
                continue
            for threshold in (0, 3000):
                fields = subprocess.check_output(
                    [exe, str(kp), str(ki), str(threshold)], text=True, timeout=5
                ).strip()
                label = 'PWM3000' if threshold else f'{ticks}ticks'
                print(f"{rev}.0,{kp},{ki},{label},{fields}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path, help="C30D 原厂 GMR 压缩包")
    parser.add_argument("--rate", type=float, choices=(.4,.5), default=.4, help="角速度目标 rad/s")
    parser.add_argument("--ticks", type=int, default=306, help="固定发令周期数，默认 306")
    parser.add_argument("--restart", action="store_true", help="比较不同零目标间隔后的同向二次起步")
    parser.add_argument("--gains", type=int, nargs=2, metavar=("KP", "KI"),
                        help="额外回放一组整数增益，仅影响离线进程")
    args = parser.parse_args()
    if not 1<=args.ticks<=2000 or (args.restart and args.ticks!=306):
        parser.error("周期数应为 1 至 2000，重启回放使用预设周期")
    gains = [(300, 300), (600, 300), (300, 150), (300, 75), (300, 0), (600, 600)]
    if args.gains:
        if any(n < 0 or n > 65535 for n in args.gains):
            parser.error("回放增益须为 0 至 65535 的整数")
        if tuple(args.gains) not in gains:
            gains.append(tuple(args.gains))
    if args.restart:
        gains = [tuple(args.gains or (300, 300))]
        print("revision,kp,ki,on_ticks,idle_ticks,end_idle_pwm,restart_pwm,ticks_to_3000")
    else:
        print("revision,kp,ki,condition,ticks,last_target_pwm,first_zero_pwm")
    for archive in args.archives:
        try:
            replay(archive, gains, args.restart, args.rate, args.ticks)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
