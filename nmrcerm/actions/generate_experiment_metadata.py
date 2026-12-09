import configparser
import os
import json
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

config = configparser.ConfigParser()
config.read(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'config.ini'))
metadata_output_path = config['METADATA'].get('OUTPUT_PATH')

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
        missing_settings = [
            name
            for name, value in (
                ("CERM_BASE_URL", metadata_server),
                ("CERM_USERNAME", user),
                ("CERM_PASSWORD", password),
                ("CERM_API_DECODE", api_decode),
            )
            if not value or not value.strip()
        ]
        if missing_settings:
            return False, (
                f"Missing CERM settings: {', '.join(missing_settings)}. "
                "Set them in the plugin's .env file or in the environment."
            )

        base_url = urlsplit(metadata_server)
        if base_url.scheme not in ("http", "https") or not base_url.hostname:
            return False, "CERM_BASE_URL must be a full HTTP or HTTPS URL."

        token = login(user, password)
        
        api_response = call_protected(token, vid)
        
        token_info = decode(token)
        
        json_path = f"{metadata_output_path}/project_{project_name}_{vid}.json"
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        
        
        with open(json_path, 'w') as f:
            json.dump(api_response["samples"], f, indent=2)

        success = True
        update_project(project_name, 'visit_id', vid)
        update_project(project_name, 'metadata_path', json_path)
        info = {"metadata_path": json_path}

    except Exception as e:
        success = False
        info = str(e)

    return success, info

def login(username: str, password: str) -> str:
    r = requests.post(f"{metadata_server}/auth/login", json={"username": username, "password": password}, verify=False)
    #r = requests.post(f"{BASE_URL}/auth/login",json={"username": username, "password": password}, verify="spring.crt")
    r.raise_for_status()
    token = r.json()["token"]
    return token

def call_protected(token: str, vid: str) -> Dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"}
    r = requests.get(f"{metadata_server}/fandango/export/json/PID{vid}", headers=headers, verify=False)
    #r = requests.get(f"{BASE_URL}/fandango/export/json", headers=headers, verify="spring.crt")
    r.raise_for_status()
    return r.json()  

def decode(token: str):
    decoded = jwt.decode(token, api_decode,
    algorithms=["HS256"])
    return decoded

def perform_action(args):
    success, info = generate_experiment_metadata(args['name'], args['vid'])
    results = {'success': success, 'info': info}
    return results
