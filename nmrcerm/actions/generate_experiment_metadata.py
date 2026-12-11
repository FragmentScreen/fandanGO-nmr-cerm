import configparser
import os
import json
import http.client
import socket
import ssl
from contextlib import closing
from pathlib import Path
import requests
import jwt
from typing import List, Dict, Any
from urllib.parse import urlsplit
from dotenv import load_dotenv
from nmrcerm.db.sqlite_db import update_project

load_dotenv()

metadata_server = os.getenv("CERM_BASE_URL")
user = os.getenv('CERM_USERNAME')
password = os.getenv('CERM_PASSWORD')
api_decode = os.getenv('CERM_API_DECODE')

PLUGIN_CONFIG = Path(__file__).resolve().parents[2] / "plugin.cfg"

def generate_experiment_metadata(project_name: str, vid: str) -> Dict[str, Any]:
    """
    Function that generates metadata for a FandanGO project based on external system

    Args:
        project_name (str): FandanGO project name
        vid (str): Visit ID for the project
        
    Returns:
        Dict: Dictionary containing success status and metadata info
    """
    try:
        config = configparser.ConfigParser()
        config.read(PLUGIN_CONFIG)
        metadata_output_path = config.get("METADATA", "OUTPUT_PATH", fallback="").strip()
        if not metadata_output_path:
            return False, "Set OUTPUT_PATH in the [METADATA] section of plugin.cfg."

        samples = fetch_visit_samples(vid)
        vid = vid.removeprefix("PID")
        json_path = f"{metadata_output_path}/project_{project_name}_{vid}.json"
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        
        
        with open(json_path, 'w') as f:
            json.dump(samples, f, indent=2)

        success = True
        update_project(project_name, 'visit_id', vid)
        update_project(project_name, 'metadata_path', json_path)
        info = {"metadata_path": json_path}

    except Exception as e:
        success = False
        info = str(e)

    return success, info

def fetch_visit_samples(vid: str) -> list:
    """Fetch the samples for a CERM visit using the ORM's PID identifier."""
    require_settings(CERM_API_DECODE=api_decode)
    validate_base_url()

    visit_number = vid.removeprefix("PID")
    if not visit_number.isascii() or not visit_number.isdecimal():
        raise ValueError("Expected a numeric CERM visit ID, optionally prefixed with PID.")

    token = login(user, password)
    decode(token)
    samples = call_protected(token, visit_number).get("samples")
    if not isinstance(samples, list) or not samples:
        raise ValueError(f"The CERM export has no samples for PID{visit_number}.")
    return samples

def require_settings(**settings):
    missing = [name for name, value in settings.items() if not value or not value.strip()]
    if missing:
        raise ValueError(
            f"Missing CERM settings: {', '.join(missing)}. "
            "Set them in the plugin's .env file or in the environment."
        )


def validate_base_url():
    require_settings(CERM_BASE_URL=metadata_server)
    base_url = urlsplit(metadata_server)
    if base_url.scheme not in ("http", "https") or not base_url.hostname:
        raise ValueError("CERM_BASE_URL must be a full HTTP or HTTPS URL.")
    try:
        port = base_url.port
    except ValueError as exc:
        raise ValueError("CERM_BASE_URL must use a numeric port from 1 to 65535.") from exc
    if port == 0 or base_url.netloc.endswith(":"):
        raise ValueError("CERM_BASE_URL must use a numeric port from 1 to 65535.")


def login(username: str, password: str) -> str:
    require_settings(CERM_USERNAME=username, CERM_PASSWORD=password)
    validate_base_url()
    response = request_cerm(
        "POST", "/auth/login",
        json={"username": username, "password": password},
    )
    token = read_api_json(response, "login").get("token")
    if not isinstance(token, str) or not token:
        raise ValueError("CERM login response did not contain a token. Check CERM_BASE_URL.")
    return token


def check_login_action(_args):
    success, message = check_connection()
    return {"success": success, "info": message}


def check_connection(visit_id=None):
    step = "login"
    try:
        if visit_id is None:
            login(user, password)
            return True, "CERM API login succeeded."
        step = "login and export"
        samples = fetch_visit_samples(visit_id)
        return True, f"CERM API login and export succeeded for {visit_id} ({len(samples)} samples)."
    except jwt.InvalidTokenError:
        return False, "CERM login succeeded, but token verification failed. Check CERM_API_DECODE."
    except (ValueError, OSError, requests.RequestException) as exc:
        return False, f"CERM {step} check failed. {connection_error_message(exc)}"


def connection_error_message(error):
    if isinstance(error, ValueError):
        return str(error)
    if isinstance(error, FileNotFoundError):
        return "CERM_CA_CERT file was not found. Check the certificate path."

    detail = str(error).lower()
    base_url = urlsplit(metadata_server)
    address = os.getenv("CERM_CONNECT_HOST") or base_url.hostname
    port = base_url.port or (443 if base_url.scheme == "https" else 80)
    if isinstance(error, (ssl.SSLError, requests.exceptions.SSLError)) or "certificate verify failed" in detail:
        return "TLS verification failed. Check CERM_CA_CERT and the hostname in CERM_BASE_URL."
    if "refused" in detail:
        return f"Connection refused at {address}:{port}. Check the API port and whether the bridge tunnel is running."
    if "timed out" in detail or isinstance(error, (TimeoutError, requests.Timeout)):
        return f"Connection timed out at {address}:{port}. Check the bridge connection and API service."
    if "name resolution" in detail or "getaddrinfo" in detail or "name or service not known" in detail:
        return f"Could not resolve {address}. Check CERM_CONNECT_HOST and CERM_BASE_URL."
    return f"Could not connect to {address}:{port}. Check the SSH tunnel and CERM API service."


def call_protected(token: str, vid: str) -> Dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"}
    response = request_cerm(
        "GET", f"/fandango/export/json/PID{vid}",
        headers=headers,
    )
    return read_api_json(response, "metadata export")


class CermHTTPSConnection(http.client.HTTPSConnection):
    """Connect to a configured address while verifying the URL hostname."""

    def __init__(self, host, port, address, context):
        super().__init__(host, port, context=context, timeout=30)
        self.address = address
        self.tls_context = context

    def connect(self):
        sock = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = self.tls_context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def request_cerm(method, path, **kwargs):
    address = os.getenv("CERM_CONNECT_HOST")
    url = metadata_server.rstrip("/") + path
    if not address:
        kwargs.setdefault("verify", os.getenv("CERM_CA_CERT") or True)
        return requests.request(method, url, timeout=30, allow_redirects=False, **kwargs)

    ca_bundle = os.getenv("CERM_CA_CERT")
    require_settings(CERM_CA_CERT=ca_bundle)
    endpoint = urlsplit(url)
    if endpoint.scheme != "https":
        raise ValueError("CERM_CONNECT_HOST requires an HTTPS CERM_BASE_URL.")
    context = ssl.create_default_context(cafile=ca_bundle)
    # The ORM certificate identifies fandango by common name and has no SAN.
    context.hostname_checks_common_name = True
    headers = dict(kwargs.get("headers", {}))
    payload = kwargs.get("json")
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        with closing(CermHTTPSConnection(endpoint.hostname, endpoint.port, address, context)) as conn:
            conn.request(method, endpoint.path, body=json.dumps(payload) if payload is not None else None,
                         headers=headers)
            with conn.getresponse() as raw:
                response = requests.Response()
                response.status_code = raw.status
                response.headers.update(raw.getheaders())
                response.url = url
                response._content = raw.read()
                return response
    except (OSError, http.client.HTTPException) as exc:
        raise requests.ConnectionError(f"Could not connect to CERM at {url}: {exc}") from exc


def read_api_json(response: requests.Response, step: str) -> Dict[str, Any]:
    if 300 <= response.status_code < 400:
        raise ValueError(
            f"CERM {step} returned an HTTP {response.status_code} redirect. "
            "Set CERM_BASE_URL to the CERM metadata API base URL."
        )
    try:
        response.raise_for_status()
        payload = response.json()
    except requests.HTTPError as exc:
        guidance = {
            (401, "login"): "The API rejected the login. Check CERM_USERNAME and CERM_PASSWORD.",
            (401, "metadata export"): "The API rejected the token.",
            (403, "login"): "The API denied access to the login route.",
            (403, "metadata export"): "The API denied access to this export.",
        }.get((response.status_code, step), "")
        if response.status_code == 404:
            guidance = "Check CERM_BASE_URL and the service route."
        elif response.status_code >= 500:
            guidance = "The API or its upstream service failed. Check with the CERM operator."
        raise ValueError(f"CERM {step} failed with HTTP {response.status_code}. {guidance}".rstrip()) from exc
    except requests.exceptions.JSONDecodeError as exc:
        raise ValueError(
            f"CERM {step} returned a non-JSON response (HTTP {response.status_code}). "
            "Check CERM_BASE_URL."
        ) from exc
    if not isinstance(payload, dict):
        raise ValueError(f"CERM {step} returned JSON without the expected object.")
    return payload

def decode(token: str):
    decoded = jwt.decode(token, api_decode,
    algorithms=["HS256"])
    return decoded

def perform_action(args):
    success, info = generate_experiment_metadata(args['name'], args['vid'])
    results = {'success': success, 'info': info}
    return results
