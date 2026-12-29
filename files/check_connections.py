#!/usr/bin/env python3
"""Checks that Jenkins can use every outside service its pipelines need.

Managed by Ansible (jenkins-cac). Run it on the Jenkins server as the jenkins user:
    sudo runuser -u jenkins -- python3 /usr/local/bin/a8s-check-connections

It only logs in and reads. It never pushes, scans or changes anything, and it
never prints a password or token.
"""
import base64
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CONFIG_FILE = os.environ.get("A8S_CHECK_CONFIG", "/etc/jenkins/check-connections.json")
TIMEOUT = 20
results = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect must not carry a login to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def report(state, name, detail):
    results.append(state)
    print(f"[{state:<4}] {name}: {detail}", flush=True)


def http(url, headers=None, data=None):
    """Returns (status, body). Status 0 means the address could not be reached."""
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "a8s-check", **(headers or {})})
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            return response.status, response.read(1_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read(100_000).decode("utf-8", "replace")
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLError):
            return 0, f"HTTPS certificate problem ({getattr(error.reason, 'verify_message', '') or error.reason.reason})"
        return 0, f"cannot be reached ({error.reason})"
    except (OSError, ValueError) as error:
        return 0, f"cannot be reached ({error})"


def basic(user, password):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def as_json(text):
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def explain(status, body, wrong_login):
    if status == 0:
        return body
    if status in (401, 403):
        return f"{wrong_login} (HTTP {status})"
    return f"unexpected answer HTTP {status}"


def owner_repo(url):
    match = re.search(r"github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/*$", url)
    return match.group(1) if match else None


def read_env_file(path):
    values = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[key] = value
    return values


def load_secrets(config):
    """Prefers what the running Jenkins really received over what the file says."""
    try:
        pid = subprocess.run(["systemctl", "show", "jenkins", "-p", "MainPID", "--value"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        with open(f"/proc/{pid}/environ", "rb") as handle:
            pairs = (item.split("=", 1) for item in handle.read().decode("utf-8", "replace").split("\0") if "=" in item)
            values = dict(pairs)
        if "REGISTRY_USER" in values:
            return values, True
    except (OSError, subprocess.SubprocessError):
        pass
    return read_env_file(config["env_file"]), False


def check_jenkins(config, from_process):
    base = f"http://127.0.0.1:{config['jenkins_port']}"
    status, body = 0, ""
    deadline = time.time() + int(config.get("jenkins_wait_seconds", 180))
    while True:
        status, body = http(base + "/login")
        if status == 200 or time.time() > deadline:
            break
        time.sleep(5)
    if status != 200:
        report("FAIL", "Jenkins", f"did not start properly, {explain(status, body, 'refused')}. See: journalctl -u jenkins -n 100")
        return
    if not from_process:
        report("FAIL", "Jenkins", "is running without the settings of casc.env. Restart it: sudo systemctl restart jenkins")
        return
    missing = [job for job in config["jobs"] if not os.path.isfile(f"{config['jenkins_home']}/jobs/{job}/config.xml")]
    if missing:
        report("FAIL", "Jenkins", "these pipelines were not created: " + ", ".join(missing))
    else:
        report("OK", "Jenkins", f"running, all {len(config['jobs'])} pipelines exist")

    status, body = http(base + "/sonarqube-webhook/")
    if status in (200, 405):
        report("OK", "SonarQube webhook", "Jenkins listens for results on /sonarqube-webhook/")
    else:
        report("FAIL", "SonarQube webhook", f"Jenkins does not listen (HTTP {status}). Is the plugin 'sonar' installed?")


def check_docker():
    try:
        done = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                              capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        report("FAIL", "Docker", f"cannot be used ({error.__class__.__name__})")
        return
    if done.returncode == 0:
        report("OK", "Docker", f"the jenkins user can use Docker {done.stdout.strip()}")
    elif "permission denied" in done.stderr.lower():
        report("FAIL", "Docker", "the jenkins user is not allowed to use Docker. Add it to the docker group and restart Jenkins")
    else:
        report("FAIL", "Docker", "is not running")


def check_harbor(config, secrets):
    host, _, project = config["registry"].partition("/")
    name = f"Harbor ({host})"
    login = basic(secrets.get("REGISTRY_USER", ""), secrets.get("REGISTRY_PASSWORD", ""))
    # First only the login: asked for a project, Harbor treats a wrong login as a visitor.
    status, body = http(f"https://{host}/v2/", login)
    if status != 200:
        report("FAIL", name, explain(status, body, "wrong registry_user or registry_password"))
        return
    query = urllib.parse.urlencode({"service": "harbor-registry", "scope": f"repository:{project}/a8s-check:pull,push"})
    status, body = http(f"https://{host}/service/token?{query}", login)
    if status != 200:
        report("FAIL", name, explain(status, body, "wrong registry_user or registry_password"))
        return
    actions = set()
    try:
        payload = as_json(body)["token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        for access in claims.get("access") or []:
            actions.update(access.get("actions") or [])
    except (KeyError, IndexError, ValueError, AttributeError):
        report("FAIL", name, "gave an answer that is not a Harbor token")
        return
    if "push" in actions:
        report("OK", name, f"login works and may push to project '{project}'")
    else:
        report("FAIL", name, f"login works, but it may not push to project '{project}'. Does the project exist?")


def check_github_token(config, secrets):
    login = basic("x-access-token", secrets.get("GITOPS_PAT_TOKEN", ""))
    for url, service, wish in ([(config["gitops_micro"], "git-receive-pack", "write to")]
                               + [(u, "git-upload-pack", "read") for u in config["read_repos"]]):
        repo = owner_repo(url)
        name = f"GitHub token ({repo or url})"
        if not repo:
            report("SKIP", name, "is not a GitHub address")
            continue
        status, body = http(f"https://github.com/{repo}.git/info/refs?service={service}", login)
        if status == 200:
            report("OK", name, f"gitops_pat_token can {wish} it")
        elif status == 404:
            report("FAIL", name, "the repository does not exist, or gitops_pat_token may not see it")
        else:
            report("FAIL", name, explain(status, body, f"gitops_pat_token is wrong, expired or may not {wish} it"))


def check_github_key(config):
    repo = owner_repo(config["gitops_mono"])
    name = f"GitHub SSH key ({repo})"
    if not repo:
        report("SKIP", "GitHub SSH key", "the monolithic GitOps address is not on GitHub")
        return
    if not os.access(config["ssh_key"], os.R_OK):
        report("FAIL", name, f"the key {config['ssh_key']} is missing or cannot be read")
        return
    # Asks for write access, then says goodbye without sending anything.
    command = ["ssh", "-i", config["ssh_key"], "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
               "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
               "-o", f"ConnectTimeout={TIMEOUT}", "git@github.com", f"git-receive-pack '{repo}.git'"]
    try:
        done = subprocess.run(command, input=b"0000", capture_output=True, timeout=TIMEOUT * 2)
    except (OSError, subprocess.SubprocessError) as error:
        report("FAIL", name, f"cannot be tested ({error.__class__.__name__})")
        return
    message = done.stderr.decode("utf-8", "replace").lower()
    if done.returncode == 0:
        report("OK", name, "can write to it")
    elif "read only" in message or "read-only" in message:
        report("FAIL", name, "the key is read only. Add it again as a deploy key and tick 'Allow write access'")
    elif "permission denied" in message:
        report("FAIL", name, f"GitHub does not know this key. Add {config['ssh_key']}.pub as a deploy key with write access")
    elif "not found" in message:
        report("FAIL", name, "GitHub knows the key, but it belongs to another repository")
    else:
        reason = (message.strip().splitlines() or ["no answer"])[-1][:150]
        report("FAIL", name, f"GitHub cannot be used over SSH, port 22 ({reason})")


def check_sonarqube(config, secrets):
    name = f"SonarQube ({config['sonarqube_url']})"
    if not secrets.get("SONARQUBE_TOKEN"):
        report("SKIP", name, "sonarqube_token is empty")
        return
    status, body = http(config["sonarqube_url"].rstrip("/") + "/api/authentication/validate",
                        basic(secrets["SONARQUBE_TOKEN"], ""))
    if status == 200 and as_json(body).get("valid") is True:
        report("OK", name, "sonarqube_token works")
    elif status == 200:
        report("FAIL", name, "sonarqube_token is wrong or expired")
    else:
        report("FAIL", name, explain(status, body, "sonarqube_token is wrong or expired"))


def check_argocd(config, secrets):
    host = re.sub(r"^https?://", "", config["argocd"]).rstrip("/")
    name = f"Argo CD ({host})"
    body = json.dumps({"username": config["argocd_user"], "password": secrets.get("ARGOCD_PASSWORD", "")}).encode()
    status, answer = http(f"https://{host}/api/v1/session", {"Content-Type": "application/json"}, body)
    if status == 200 and as_json(answer).get("token"):
        report("OK", name, "argocd_password works")
    elif status in (200, 404):
        report("FAIL", name, f"this address is not Argo CD (HTTP {status}). Check its nginx and DNS")
    else:
        report("FAIL", name, explain(status, answer, "argocd_password is wrong"))


def check_defectdojo(config, secrets):
    name = f"DefectDojo ({config['defectdojo_url']})"
    if not secrets.get("DEFECTDOJO_API_TOKEN"):
        report("SKIP", name, "defectdojo_api_token is empty")
        return
    status, body = http(config["defectdojo_url"].rstrip("/") + "/api/v2/user_profile/",
                        {"Authorization": "Token " + secrets["DEFECTDOJO_API_TOKEN"], "Accept": "application/json"})
    if status == 200 and as_json(body):
        report("OK", name, "defectdojo_api_token works")
    else:
        report("FAIL", name, explain(status, body, "defectdojo_api_token is wrong"))


def main():
    with open(CONFIG_FILE, encoding="utf-8") as handle:
        config = json.load(handle)
    secrets, from_process = load_secrets(config)
    check_jenkins(config, from_process)
    check_docker()
    check_harbor(config, secrets)
    check_github_token(config, secrets)
    check_github_key(config)
    check_sonarqube(config, secrets)
    check_argocd(config, secrets)
    check_defectdojo(config, secrets)
    failed = results.count("FAIL")
    print(f"Result: {results.count('OK')} OK, {failed} failed, {results.count('SKIP')} skipped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
