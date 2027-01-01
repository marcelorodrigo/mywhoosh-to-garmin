"""MyWhoosh service for handling authentication and activity downloads."""

import os
import time
import uuid
import tempfile
import requests
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

LOGIN_ACTION = 1001
FORCE_LOGIN_ACTION = 7001
LOGIN_TYPE_SESSION_BUSY = 4


class MyWhooshService:
    """Service for interacting with MyWhoosh API."""

    def __init__(
        self,
        email: str,
        password: str,
        device_id: Optional[str] = None,
        force_login: bool = False,
    ):
        """Initialize MyWhooshService with credentials.

        Args:
            email: MyWhoosh account email
            password: MyWhoosh account password
            device_id: Stable device ID sent to MyWhoosh (generated if omitted)
            force_login: If True, retry with Action 7001 on LoginType 4, which
                signs out other active MyWhoosh sessions
        """
        self.email = email
        self.password = password
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.whoosh_id: Optional[str] = None
        self.logger = logging.getLogger(__name__)
        self.force_login = force_login
        self.device_id = (device_id or "").strip()
        if not self.device_id:
            self.device_id = str(uuid.uuid4())
            self.logger.warning(
                "No MYWHOOSH_DEVICE_ID configured; using a random device ID. "
                "Set MYWHOOSH_DEVICE_ID in .env to avoid device trust verification."
            )

    def _build_login_payload(self) -> Dict[str, Any]:
        """Build the login payload shared by normal and force login."""
        return {
            "Username": self.email,
            "Password": self.password,
            "Platform": "Android",
            "Action": LOGIN_ACTION,
            "CorrelationId": str(uuid.uuid4()),
            "DeviceId": self.device_id,
            "Authorization": ""
        }

    def _login(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Send a login request with the given payload."""
        response = requests.post(
            "https://services.mywhoosh.com/http-service/api/login",
            json=payload,
            timeout=30
        )
        response.raise_for_status()
        return response.json()

    def authenticate(self, allow_force: Optional[bool] = None) -> None:
        """Authenticate with MyWhoosh.

        Args:
            allow_force: Whether LoginType 4 may retry with Action 7001.
                Defaults to self.force_login. Pass False for re-auth after a
                token expiry so a live session is not signed out mid-run.

        Raises:
            RuntimeError: If authentication fails
        """
        self.logger.info(f"Authenticating with MyWhoosh as {self.email}...")
        use_force = self.force_login if allow_force is None else allow_force

        try:
            payload = self._build_login_payload()
            data = self._login(payload)

            if (
                not data.get("Success")
                and data.get("LoginType") == LOGIN_TYPE_SESSION_BUSY
                and use_force
            ):
                self.logger.warning(
                    "LoginType 4 detected; retrying with force login (Action 7001). "
                    "This signs out other active MyWhoosh sessions."
                )
                # Official client re-sends the same request with only Action changed
                payload = {**payload, "Action": FORCE_LOGIN_ACTION}
                data = self._login(payload)

            if data.get("Success"):
                self.access_token = data.get("AccessToken")
                self.whoosh_id = data.get("WhooshId")
                self.refresh_token = data.get("RefreshToken")
                
                self.logger.info(f"Successfully authenticated with MyWhoosh")
                self.logger.info(f"WhooshId: {self.whoosh_id}")
                if self.access_token:
                    self.logger.debug(f"Access token: {self.access_token[:50]}...")

            else:
                message = data.get("Message", "Unknown error")
                login_type = data.get("LoginType")
                self.logger.error(f"Authentication failed (LoginType {login_type}): {message}")
                if login_type == LOGIN_TYPE_SESSION_BUSY:
                    hint = (
                        "Alternatively, set MYWHOOSH_FORCE_LOGIN=true to force login and end other sessions."
                        if not use_force
                        else "Force login (Action 7001) did not clear the other session."
                    )
                    raise RuntimeError(
                        f"Authentication failed (LoginType 4): {message} "
                        f"Log out of all MyWhoosh devices or wait for the session to expire, then retry. {hint}"
                    )
                if "device trust" in message.lower():
                    raise RuntimeError(
                        f"Authentication failed: {message} "
                        "Verify MYWHOOSH_DEVICE_ID is set to a stable UUID and retry."
                    )
                raise RuntimeError(f"Authentication failed: {message}")

        except RuntimeError:
            raise
        except requests.RequestException as e:
            self.logger.exception(f"Network error during authentication: {e}")
            raise RuntimeError(f"Network error during authentication: {e}") from e
        except Exception as e:
            self.logger.exception(f"Failed to authenticate with MyWhoosh: {e}")
            raise RuntimeError(f"Authentication failed: {e}") from e

    def get_activities(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Fetch activities from MyWhoosh.

        Args:
            limit: Maximum number of activities to fetch

        Returns:
            List of activity dictionaries

        Raises:
            RuntimeError: If not authenticated or fetch fails
        """
        if not self.access_token:
            raise RuntimeError("Must authenticate before fetching activities")

        self.logger.info("Fetching activities from MyWhoosh...")

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "MyWhoosh-Python-Client/1.0"
        }

        # Try different payload strategies
        payloads_to_try = [
            {"page": 1, "limit": limit, "sortDate": "DESC"},  # Required sortDate parameter
            {"page": 1, "limit": limit, "sortDate": "ASC"},
        ]

        last_error = None
        
        for i, payload in enumerate(payloads_to_try, 1):
            try:
                self.logger.debug(f"Trying payload strategy {i}/{len(payloads_to_try)}: {payload}")
                
                response = requests.post(
                    "https://service14.mywhoosh.com/v2/rider/profile/activities",
                    headers=headers,
                    json=payload,
                    timeout=30
                )

                if response.status_code == 200:
                    data = response.json()
                    self.logger.debug(f"Response structure: {list(data.keys())}")
                    
                    # Extract activities from response - handle new API structure
                    if isinstance(data, list):
                        activities = data
                    elif isinstance(data, dict):
                        # New API returns {data: {results: [...]}}
                        if 'data' in data and isinstance(data['data'], dict):
                            activities = data['data'].get('results', [])
                        elif 'data' in data and isinstance(data['data'], list):
                            activities = data['data']
                        else:
                            activities = (
                                data.get('activities') or 
                                data.get('results') or
                                data.get('rides') or
                                data.get('rideHistory') or
                                []
                            )
                    else:
                        activities = []
                    
                    self.logger.info(f"Found {len(activities)} activities")
                    return activities

                elif response.status_code == 401:
                    self.logger.warning("Token expired, re-authenticating...")
                    # Never force login on re-auth: it would sign out a live session
                    self.authenticate(allow_force=False)
                    # Retry with new token
                    headers["Authorization"] = f"Bearer {self.access_token}"
                    continue

                else:
                    last_error = f"HTTP {response.status_code}: {response.text}"
                    self.logger.warning(f"Payload {payload} failed: {last_error}")
                    continue

            except requests.RequestException as e:
                last_error = str(e)
                self.logger.warning(f"Payload {payload} failed with network error: {e}")
                continue
            except Exception as e:
                last_error = str(e)
                self.logger.warning(f"Payload {payload} failed: {e}")
                continue

        # If we get here, all strategies failed
        error_msg = f"Could not fetch activities. Last error: {last_error}"
        self.logger.error(error_msg)
        raise RuntimeError(error_msg)

    def get_latest_activity(self) -> Optional[Dict[str, Any]]:
        """Get the most recent activity.

        Returns:
            Latest activity dictionary or None if no activities found

        Raises:
            RuntimeError: If not authenticated or fetch fails
        """
        activities = self.get_activities(limit=1)
        
        if not activities:
            self.logger.info("No activities found")
            return None

        latest = activities[0]
        
        # Log activity details
        activity_id = latest.get('id', latest.get('_id', 'unknown'))
        activity_name = latest.get('name', latest.get('title', 'Unknown Activity'))
        activity_date = latest.get('date', latest.get('startTime', latest.get('createdAt', 'unknown')))
        
        self.logger.info(f"Latest activity: {activity_name}")
        self.logger.info(f"Activity ID: {activity_id}")
        self.logger.info(f"Activity date: {activity_date}")
        
        return latest

    def download_activity(self, activity: Dict[str, Any]) -> str:
        """Download activity FIT file.

        Args:
            activity: Activity dictionary from get_activities()

        Returns:
            Path to downloaded FIT file

        Raises:
            RuntimeError: If download fails
        """
        activity_id = activity.get('id', activity.get('_id', 'unknown'))
        activity_file_id = activity.get('activityFileId')
        self.logger.info(f"Downloading activity {activity_id}...")

        if not self.access_token or not self.whoosh_id:
            raise RuntimeError("Must authenticate before downloading activities")
        
        if not activity_file_id:
            raise ValueError(f"Activity {activity_id} has no activityFileId")
        
        # Get presigned S3 URL from the download-activity-file API endpoint
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "key": self.whoosh_id,
            "fileId": activity_file_id
        }
        
        try:
            response = requests.post(
                "https://service14.mywhoosh.com/v2/rider/profile/download-activity-file",
                json=payload,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            
            data = response.json()
            
            if data.get('error'):
                raise RuntimeError(f"API error: {data.get('message')}")
            
            download_url = data.get('data')
            if not isinstance(download_url, str) or not download_url.startswith('http'):
                raise RuntimeError(f"Invalid download URL in response: {data}")
                
        except requests.RequestException as e:
            raise RuntimeError(f"Failed to get download URL: {e}") from e

        # Download the FIT file from S3
        try:
            response = requests.get(download_url, timeout=60)
            response.raise_for_status()

            file_size = len(response.content)
            self.logger.info(f"Downloaded {file_size:,} bytes")

            # Save to temporary directory
            timestamp = int(time.time())
            temp_dir = tempfile.gettempdir()
            file_path = os.path.join(temp_dir, f"mywhoosh_{activity_id}_{timestamp}.fit")

            with open(file_path, 'wb') as f:
                f.write(response.content)

            self.logger.info(f"Saved to: {file_path}")


            # Verify it's a valid FIT file
            with open(file_path, 'rb') as f:
                header = f.read(14)  # FIT header is 14 bytes
                
                # Check for FIT magic bytes at offset 8-11
                if len(header) >= 12:
                    if header[8:12] == b'.FIT':
                        self.logger.info("✓ Valid FIT file header detected")
                    else:
                        self.logger.warning(
                            f"File doesn't have expected FIT magic bytes. "
                            f"Header: {header[:12].hex()}"
                        )
                else:
                    self.logger.warning(f"File too small: {len(header)} bytes")

            return file_path

        except requests.RequestException as e:
            self.logger.exception(f"Failed to download activity: {e}")
            raise RuntimeError(f"Download failed: {e}") from e
        except Exception as e:
            self.logger.exception(f"Error during download: {e}")
            raise RuntimeError(f"Download error: {e}") from e
