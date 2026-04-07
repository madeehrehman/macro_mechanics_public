"""Quick test script to verify communities API endpoints are accessible."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_imports():
    """Test that all necessary modules can be imported."""
    print("Testing imports...")
    
    try:
        from macro_mechanics.api.routers import communities
        print("[OK] Communities router imported")
        
        from macro_mechanics.communities.service import CommunityService
        print("[OK] CommunityService imported")
        
        from macro_mechanics.communities.migrations import create_communities_tables
        print("[OK] Migration function imported")
        
        from macro_mechanics.database.models import (
            Community,
            CommunityMember,
            CommunityLeader,
            CommunityVote,
            CommunityActivity,
        )
        print("[OK] All community models imported")
        
        from macro_mechanics.api.app import create_app
        app = create_app()
        print("[OK] FastAPI app created successfully")
        
        # Check routes
        routes = [r.path for r in app.routes if hasattr(r, 'path') and 'communities' in r.path]
        print(f"\n[OK] Found {len(routes)} community routes:")
        for route in sorted(routes):
            print(f"   - {route}")
        
        return True
    except Exception as e:
        print(f"[ERROR] Import failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_imports()
    sys.exit(0 if success else 1)

