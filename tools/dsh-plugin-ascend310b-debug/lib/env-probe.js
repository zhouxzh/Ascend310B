import { packagesForCase } from './compat.js';

// Generate board-side diagnostics only. Callers supply the CANN and conda paths.
export function environmentScript(caseId = null, { context = false } = {}) {
	const packages = JSON.stringify(packagesForCase(caseId));
	return `(
set +u
export PYTHONDONTWRITEBYTECODE=1
if [ ! -r "$CONDA_SH" ] || ! . "$CONDA_SH" >/dev/null 2>&1; then echo "conda=unavailable"; exit 0; fi
if ! conda activate ascend >/dev/null 2>&1; then echo "activation=failed"; exit 0; fi
echo "present=true"
echo "name=$CONDA_DEFAULT_ENV"
echo "prefix=$CONDA_PREFIX"
if [ "$CONDA_DEFAULT_ENV" != ascend ] || [ ! -x "$CONDA_PREFIX/bin/python" ]; then exit 0; fi
py="$CONDA_PREFIX/bin/python"
"$py" -B -c 'import site,sys; print("executable="+sys.executable); print("version="+sys.version.split()[0]); print("isolated="+str(not site.ENABLE_USER_SITE).lower())'
if [ ! -r "$CANN_SET_ENV" ] || ! . "$CANN_SET_ENV" >/dev/null 2>&1; then echo "cann_active=false"; exit 0; fi
echo "cann_active=true"
export PYTHONNOUSERSITE=1
"$py" -B -c 'import site, sysconfig, importlib.util
print("policy_isolated="+str(not site.ENABLE_USER_SITE).lower())
print("abi="+str(sysconfig.get_config_var("SOABI")))
names=${packages}
print("packages="+",".join(n+":"+str(importlib.util.find_spec(n) is not None).lower() for n in names))'
"$py" -B -c 'import acl; print("acl_path="+str(acl.__file__)); print("acl=ok")' 2>&1 || echo "acl=failed"
"$py" -B -c 'import aclruntime; print("aclruntime=ok")' 2>&1 || echo "aclruntime=failed"
"$py" -B -c 'import importlib
results=[]
for name in ${packages}:
 try: importlib.import_module(name); results.append(name+":ok")
 except Exception as exc: results.append(name+":"+type(exc).__name__)
print("imports="+",".join(results))' 2>&1
${context ? `"$py" -B -c 'import mindspore; mindspore.set_context(device_target="Ascend",device_id=0); print("mindspore_context=ok")' 2>&1 || echo "mindspore_context=failed"
"$py" -B -c 'import importlib
results=[]
for name in ("torch_npu","mindspore_lite"):
 try: importlib.import_module(name); results.append(name+":ok")
 except Exception as exc: results.append(name+":"+type(exc).__name__)
print("optional_imports="+",".join(results))' 2>&1` : ''}
)`;
}
