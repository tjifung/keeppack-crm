from fastapi import Header, HTTPException, Depends
from typing import Dict, Optional
import gspread
from google.oauth2.credentials import Credentials
from src.sheets import SheetManager
from src.crm.manager import CRMManager
import os

# Cache CRM sessions by Access Token to preserve data caching (Quota protection)
# In a real production app, use Redis or Memcached.
_user_sessions: Dict[str, CRMManager] = {}

async def get_crm_session(
    authorization: Optional[str] = Header(None),
    x_sheet_id: Optional[str] = Header(None)
) -> CRMManager:
    """
    Dependency that returns a CRMManager authenticated with the user's Bearer token.
    Supports Singleton fallback for Local Dev if no header is present (and not in Render).
    """

    if os.getenv("KEEPPACK_TEAM_MODE") == "true":
        from api.team import team_session
        return team_session(authorization, x_sheet_id)
    if not authorization:
        raise HTTPException(status_code=401, detail="Bearer token required; server credential fallback disabled.")

    # 2. Multi-Tenant / SaaS Mode
    token = authorization.replace("Bearer ", "").strip()
    if not token:
         raise HTTPException(status_code=401, detail="Invalid authorization header")

    # MOCK MODE check
    if os.getenv("MOCK_DATA_MODE") == "true":
        # Accept any token, or specific mock token
        print("[MockMode] Using isolated example data")
        from src.services.local_json import MockSheetManager
        
        # We can cache mock sessions too if we want, but it's file based so cheap to re-init
        sm = MockSheetManager() # Uses data/mock_crm.json
        sheet_name = x_sheet_id if x_sheet_id else "Sales Pipeline 2026"
        return CRMManager(sm, sheet_name=sheet_name)

    # Return cached session if available
    # Note: Tokens rotate, so this dict will grow. We should clear it periodically?
    # For MVP, it's fine.
    cache_key = f"{token}::{x_sheet_id or 'default'}"
    if cache_key in _user_sessions:
        return _user_sessions[cache_key]

    try:
        # Create Credentials from Access Token
        # NOTE: We only have access_token here. Refresh handled by Frontend (NextAuth).
        creds = Credentials(token=token)
        gc = gspread.authorize(creds)
        
        # Instantiate CRM Manager for this user
        # We assume the user has the "Sales Pipeline 2026" sheet.
        # If not, errors will occur in methods, can be handled there.
        sm = SheetManager(gc)
        # Use provided sheet_id or default
        sheet_name = x_sheet_id if x_sheet_id else "Sales Pipeline 2026"
        crm = CRMManager(sm, sheet_name=sheet_name)
        
        _user_sessions[cache_key] = crm
        return crm
        
    except Exception as e:
        print(f"Auth Error: {e}")
        raise HTTPException(status_code=401, detail="Invalid or expired token")
