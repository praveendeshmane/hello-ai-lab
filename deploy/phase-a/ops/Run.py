"""Run from the original Hello AI checkout on Windows with Python 3.12."""
import base64, hashlib, io, json, os, re, subprocess, sys, tarfile, textwrap
from pathlib import Path

TAG = "a-bf966010d660810a1628"
DIGEST = "sha256:6954a11f33ffae9ceec0d5d6df1ab6e0a719aed02c5bfa653a59e2990ab9a731"
STACK=Path(__file__).resolve().parent.parent
REMOTE={
    "run.sh": "scripts/run.sh",
    "retry.sh": "scripts/retry.sh",
    "backup.sh": "backup/backup.sh",
    "export.py": "backup/export.py",
    "monitor.sh": "monitoring/monitor.sh",
    "probe.py": "tests/probe.py",
    "guard.py": "security/guard.py",
    "patch.yaml": "security/patch.yaml",
    "access.yaml": "security/access.yaml"
}
FILES=['run.sh','probe.py','monitor.sh','guard.py','access.yaml','patch.yaml','backup.sh','export.py']
def read(*cmd):
    return subprocess.check_output(cmd).decode("utf-8-sig").strip()
def check(value, msg):
    if not value: raise RuntimeError(msg)
def make_block(stack, image):
    check(re.fullmatch(r"[0-9]{12}\.dkr\.ecr\.ap-south-1\.amazonaws\.com/hello-ai-dev-phase-a-api@sha256:[a-f0-9]{64}",image),"Unexpected registry")
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w:gz") as tar:
        for name in FILES:
            path=stack/REMOTE[name]
            check(path.is_file() and not path.is_symlink(), "Missing or linked stack file: "+name)
            data=path.read_bytes().replace(b"\r\n",b"\n")
            entry=tarfile.TarInfo(name)
            entry.size=len(data)
            tar.addfile(entry,io.BytesIO(data))
    data=buf.getvalue()
    digest=hashlib.sha256(data).hexdigest()
    encoded="\n".join(textwrap.wrap(base64.b64encode(data).decode("ascii"),96))
    return """sudo -n bash -s <<'END_HELLO_AI'
set -eu
umask 077
if systemctl is-active --quiet hello-a14-run.service; then
  echo "Deployment already running. Check journal."
  exit 1
fi
work=$(mktemp -d /var/tmp/hello-ai.XXXXXXXX)
cd "$work"
trap 'rm -rf "$work"' EXIT
base64 -d >stack.tgz <<'END_ARCHIVE'
""" + encoded + """
END_ARCHIVE
echo '""" + digest + """  stack.tgz' | sha256sum -c -
tar -xzf stack.tgz
systemd-run --unit=hello-a14-run --collect --property="WorkingDirectory=$work" --setenv="IMAGE=""" + image + """" /bin/bash -c '
set -eu
work=$PWD
trap "rm -rf -- $work" EXIT
bash run.sh
'
trap - EXIT
echo 'Follow progress with: sudo journalctl -u hello-a14-run -n 30 -f'
END_HELLO_AI
"""
def main():
    os.environ.update(AWS_PROFILE="hello-ai", AWS_DEFAULT_REGION="ap-south-1", AWS_REGION="ap-south-1", AWS_PAGER="")
    check(read("aws","sts","get-caller-identity","--query","Account","--output","text")=="534545247213","Account mismatch")
    check(read("git","branch","--show-current")=="phase-a/self-hosted-llm","Switch to the Phase A branch")
    def output(name):
        return read("terraform","-chdir=infra/phase-a/environments/dev","output","-raw",name)
    node=output("phase_a_node_id")
    check(node=="i-0161fd77c1b7f6ac8","Node mismatch")
    repo=output("phase_a_registry")
    check(re.fullmatch("i-[0-9a-f]+",node),"Invalid node")
    account=read("aws","sts","get-caller-identity","--query","Account","--output","text")
    check(repo==account+".dkr.ecr.ap-south-1.amazonaws.com/hello-ai-dev-phase-a-api","Unexpected account or repo")
    info=json.loads(read("aws","ec2","describe-instances","--instance-ids",node,"--output","json"))["Reservations"][0]["Instances"][0]
    check(info["State"]["Name"]=="running" and any(t["Key"]=="Name" and t["Value"]=="hello-ai-dev-phase-a-node" for t in info["Tags"]),"Wrong node or stopped")
    global TAG,DIGEST
    if len(sys.argv)>1:
        check(len(sys.argv)==3 and re.fullmatch(r"ci-[0-9a-f]{40}-[0-9]+-[0-9]+",sys.argv[1]),"Expected CI tag and digest")
        TAG,DIGEST=sys.argv[1:]
    sha=read("aws","ecr","describe-images","--repository-name",repo.split("/")[1],"--image-ids","imageTag="+TAG,"--query","imageDetails[0].imageDigest","--output","text")
    check(sha==DIGEST,"Published image does not match this recovery package")
    block=make_block(STACK,repo+"@"+sha)
    # Pass the block as text on stdin, never as PowerShell code.
    subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command","Set-Clipboard -Value ([Console]::In.ReadToEnd())"],input=block.encode("ascii"),check=True)
    print("Verified",node,TAG,". Clipboard contains the Linux installer. Paste only after the remote $ prompt.",flush=True)
    subprocess.run(["aws","ssm","start-session","--target",node,"--region","ap-south-1","--profile","hello-ai"],check=True)
if __name__=="__main__":
    try: main()
    except Exception as exc: sys.exit("Stopped: "+str(exc))
