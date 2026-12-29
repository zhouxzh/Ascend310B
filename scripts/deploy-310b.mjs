// 仅由明确执行的部署命令调用，构建和预览均不会连接服务器。
import { spawnSync } from "node:child_process";
import { randomUUID, createHash } from "node:crypto";
import { closeSync, createReadStream, mkdirSync, openSync, readFileSync, unlinkSync } from "node:fs";
import { checkSite } from "./check-site.mjs";
import { siteConfig } from "./site-config.mjs";

const {
  DEPLOY_HOST: host, DEPLOY_PORT: port = "22", DEPLOY_USER: user, DEPLOY_ROOT: root,
  DEPLOY_KNOWN_HOSTS: knownHosts, DEPLOY_SUDO: useSudo = "0",
} = process.env;
const dryRun = process.argv[2] === "--dry-run";
if (process.argv.length !== (dryRun ? 3 : 2)) throw new Error("仅支持 --dry-run");
if (useSudo !== "0" && useSudo !== "1") throw new Error("DEPLOY_SUDO 仅支持 0 或 1");
if (!/^[a-zA-Z0-9][\w.-]*$/.test(host ?? "") || !/^[a-zA-Z_][\w.-]*$/.test(user ?? "") ||
    !/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535 ||
    !/^(?:\/[\w.-]+)+$/.test(root ?? "") || root.split("/").some(p => p === "." || p === "..")) {
  throw new Error("请配置 DEPLOY_HOST、DEPLOY_USER、DEPLOY_ROOT 和可选的 DEPLOY_PORT。根目录须为专用绝对路径。");
}
const { output } = siteConfig("310b");
checkSite("310b");
const release = new Date().toISOString().replace(/[-:.]/g, "") + "-" + randomUUID().slice(0, 8);
mkdirSync("tmp/site-deploy", { recursive: true });
const archive = `tmp/site-deploy/${release}.tar.gz`;
function run(cmd, args, stdin = "ignore") {
  const result = spawnSync(cmd, args, { stdio: [stdin, "inherit", "inherit"] });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${cmd} 执行失败`);
}
try {
  run("tar", ["-czf", archive, "-C", output, "."]);
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(archive)) hash.update(chunk);
  const digest = hash.digest("hex");
  console.log(`${output} → ${host}:${root}/releases/${release} (SHA-256 ${digest})`);
  if (dryRun) {
    console.log("仅检查本地压缩包，未连接服务器。");
  } else {
    const script = readFileSync(new URL("./publish-310b-release.sh", import.meta.url), "utf8")
      .replaceAll("\r\n", "\n");
    const command = `set -- '${root}' '${release}' '${digest}'\n${script}`;
    const remoteCommand = useSudo === "1"
      ? `sudo -n sh -c '${command.replaceAll("'", "'\\''")}'`
      : command;
    const sshOptions = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"];
    if (knownHosts) sshOptions.push("-o", `UserKnownHostsFile=${knownHosts}`);
    const fd = openSync(archive, "r");
    try {
      run("ssh", [...sshOptions, "-p", port, `${user}@${host}`, remoteCommand], fd);
    } finally {
      closeSync(fd);
    }
  }
} finally {
  try { unlinkSync(archive); } catch (error) { if (error.code !== "ENOENT") throw error; }
}
