"""Communities API router.

Provides endpoints for:
- Community CRUD operations
- Membership management (join/leave)
- Voting and elections
- Activity tracking
- User reporting
"""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from loguru import logger

from macro_mechanics.api.dependencies import get_config, get_current_active_user, optional_auth
from macro_mechanics.config import Config
from macro_mechanics.communities.service import CommunityService
from macro_mechanics.database.models import User, Community, CommunityMember, CommunityLeader

router = APIRouter(prefix="/communities", tags=["communities"])


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class CommunityCreateRequest(BaseModel):
    """Request to create a community."""
    name: str
    description: Optional[str] = None
    visibility: str = "public"  # public or private


class CommunityUpdateRequest(BaseModel):
    """Request to update a community."""
    name: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[str] = None


class CommunityResponse(BaseModel):
    """Community information."""
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    visibility: str
    creator_id: int
    creator_username: Optional[str] = None
    member_count: int
    active_user_threshold_reached: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
    current_leader: Optional[dict] = None
    user_membership: Optional[dict] = None  # User's membership info if authenticated
    
    class Config:
        from_attributes = True


class MemberResponse(BaseModel):
    """Community member information."""
    id: int
    user_id: int
    username: Optional[str] = None
    role: str
    joined_at: datetime
    last_active_at: Optional[datetime] = None
    is_active: bool
    
    class Config:
        from_attributes = True


class VoteRequest(BaseModel):
    """Request to cast a vote."""
    candidate_user_id: int


class VoteResponse(BaseModel):
    """Vote information."""
    success: bool
    message: str


class ElectionResultsResponse(BaseModel):
    """Election results for a cycle."""
    cycle_date: str
    candidates: List[dict]
    total_votes: int


class ReportUserRequest(BaseModel):
    """Request to report a user."""
    reported_user_id: int
    reason: str


class ReportUserResponse(BaseModel):
    """Report user response."""
    success: bool
    message: str


class ActivityStatsResponse(BaseModel):
    """Activity statistics."""
    community_id: int
    date: str
    active_users: int
    total_activities: int


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _community_to_response(
    community: Community,
    current_user_id: Optional[int] = None,
    service: Optional[CommunityService] = None,
) -> dict:
    """Convert Community model to response dict."""
    # Objects are expunged from session, so we can access attributes normally
    from macro_mechanics.database.models import User
    from macro_mechanics.database.session import marketdata_session_scope
    
    creator_id = community.creator_id
    
    # Always fetch creator username separately to avoid detached session issues
    creator_username = None
    if service and creator_id:
        try:
            with marketdata_session_scope(service.settings) as session:
                user = session.query(User).filter(User.id == creator_id).first()
                creator_username = user.username if user else None
        except Exception:
            creator_username = None
    
    response = {
        "id": community.id,
        "name": community.name,
        "slug": community.slug,
        "description": community.description,
        "visibility": community.visibility,
        "creator_id": creator_id,
        "creator_username": creator_username,
        "member_count": community.member_count,
        "active_user_threshold_reached": community.active_user_threshold_reached,
        "is_active": community.is_active,
        "created_at": community.created_at,
        "updated_at": community.updated_at,
        "current_leader": None,
        "user_membership": None,
    }
    
    # Add current leader if exists
    if service and response.get("active_user_threshold_reached"):
        leader = service.get_current_leader(response["id"])
        if leader:
            leader_user_id = leader.user_id
            
            # Fetch leader username separately to avoid detached session issues
            leader_username = None
            if leader_user_id:
                try:
                    with marketdata_session_scope(service.settings) as session:
                        user = session.query(User).filter(User.id == leader_user_id).first()
                        leader_username = user.username if user else None
                except Exception:
                    leader_username = None
            
            response["current_leader"] = {
                "user_id": leader_user_id,
                "username": leader_username,
                "term_start_date": leader.term_start_date.isoformat() if leader.term_start_date else None,
                "term_end_date": leader.term_end_date.isoformat() if leader.term_end_date else None,
                "vote_count": leader.vote_count,
            }
    
    # Add user membership if authenticated
    if current_user_id and service:
        membership = service.get_user_membership(response["id"], current_user_id)
        if membership:
            response["user_membership"] = {
                "role": membership.role,
                "joined_at": membership.joined_at.isoformat() if membership.joined_at else None,
                "last_active_at": membership.last_active_at.isoformat() if membership.last_active_at else None,
                "is_active": membership.is_active,
            }
    
    return response


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("", response_model=CommunityResponse, status_code=status.HTTP_201_CREATED)
async def create_community(
    request: CommunityCreateRequest,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Create a new community (intermediate tier only, max 5)."""
    service = CommunityService(config.database, config.email)
    
    community, error = service.create_community(
        creator_id=current_user.id,
        name=request.name,
        description=request.description,
        visibility=request.visibility,
    )
    
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return _community_to_response(community, current_user.id, service)


@router.get("", response_model=List[CommunityResponse])
async def list_communities(
    visibility: Optional[str] = Query(None, description="Filter by visibility (public/private)"),
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """List communities (public or user's communities if authenticated)."""
    service = CommunityService(config.database, config.email)
    
    user_id = current_user.id if current_user else None
    communities = service.list_communities(
        user_id=user_id,
        visibility=visibility,
        include_private_for_user=True,
    )
    
    return [_community_to_response(c, user_id, service) for c in communities]


@router.get("/{community_id}", response_model=CommunityResponse)
async def get_community(
    community_id: int,
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get community details by ID."""
    service = CommunityService(config.database, config.email)
    
    community = service.get_community(community_id)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    # Check visibility
    if community.visibility == "private":
        user_id = current_user.id if current_user else None
        if not user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Private community - authentication required")
        
        membership = service.get_user_membership(community_id, user_id)
        if not membership:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this community")
    
    user_id = current_user.id if current_user else None
    return _community_to_response(community, user_id, service)


@router.get("/slug/{slug}", response_model=CommunityResponse)
async def get_community_by_slug(
    slug: str,
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get community details by slug."""
    service = CommunityService(config.database, config.email)
    
    community = service.get_community_by_slug(slug)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    # Check visibility
    if community.visibility == "private":
        user_id = current_user.id if current_user else None
        if not user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Private community - authentication required")
        
        membership = service.get_user_membership(community.id, user_id)
        if not membership:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this community")
    
    user_id = current_user.id if current_user else None
    return _community_to_response(community, user_id, service)


@router.put("/{community_id}", response_model=CommunityResponse)
async def update_community(
    community_id: int,
    request: CommunityUpdateRequest,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Update community (admin/leader only)."""
    service = CommunityService(config.database, config.email)
    
    community, error = service.update_community(
        community_id=community_id,
        user_id=current_user.id,
        name=request.name,
        description=request.description,
        visibility=request.visibility,
    )
    
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return _community_to_response(community, current_user.id, service)


@router.delete("/{community_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_community(
    community_id: int,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Delete community (creator/admin only)."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.delete_community(community_id, current_user.id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)


# =============================================================================
# MEMBERSHIP ENDPOINTS
# =============================================================================

@router.post("/{community_id}/join", status_code=status.HTTP_200_OK)
async def join_community(
    community_id: int,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Join a community."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.join_community(community_id, current_user.id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return {"success": True, "message": "Successfully joined community"}


@router.post("/{community_id}/leave", status_code=status.HTTP_200_OK)
async def leave_community(
    community_id: int,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Leave a community."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.leave_community(community_id, current_user.id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return {"success": True, "message": "Successfully left community"}


@router.get("/{community_id}/members", response_model=List[MemberResponse])
async def get_members(
    community_id: int,
    include_inactive: bool = Query(False, description="Include inactive members"),
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get all members of a community."""
    service = CommunityService(config.database, config.email)
    
    # Check visibility
    community = service.get_community(community_id)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    if community.visibility == "private":
        user_id = current_user.id if current_user else None
        if not user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authentication required")
        
        membership = service.get_user_membership(community_id, user_id)
        if not membership:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this community")
    
    members = service.get_members(community_id, include_inactive=include_inactive)
    
    # Fetch usernames for all members (avoid detached session issues)
    from macro_mechanics.database.models import User
    from macro_mechanics.database.session import marketdata_session_scope
    user_id_to_username = {}
    if members:
        user_ids = [m.user_id for m in members if m.user_id]
        if user_ids:
            try:
                with marketdata_session_scope(config.database) as session:
                    users = session.query(User).filter(User.id.in_(user_ids)).all()
                    user_id_to_username = {u.id: u.username for u in users}
            except Exception:
                pass  # If fetch fails, usernames will be None
    
    # Convert to response format
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "username": user_id_to_username.get(m.user_id) if m.user_id else None,
            "role": m.role,
            "joined_at": m.joined_at,
            "last_active_at": m.last_active_at,
            "is_active": m.is_active,
        }
        for m in members
    ]


@router.delete("/{community_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    community_id: int,
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Remove a member (admin/leader only)."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.remove_member(community_id, user_id, current_user.id)
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)


# =============================================================================
# ACTIVITY ENDPOINTS
# =============================================================================

@router.post("/{community_id}/activity", status_code=status.HTTP_200_OK)
async def record_activity(
    community_id: int,
    activity_type: str = Query("page_view", description="Type of activity"),
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Record user activity in a community (automatic on page view)."""
    service = CommunityService(config.database, config.email)
    
    # Check user is a member
    membership = service.get_user_membership(community_id, current_user.id)
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Must be a member to record activity")
    
    service.record_activity(community_id, current_user.id, activity_type)
    
    # Check threshold (non-blocking)
    service.check_and_update_active_user_threshold(community_id)
    
    return {"success": True, "message": "Activity recorded"}


@router.get("/{community_id}/activity/stats", response_model=ActivityStatsResponse)
async def get_activity_stats(
    community_id: int,
    activity_date: Optional[date] = Query(None, description="Date to check (default: today)"),
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get activity statistics for a community."""
    service = CommunityService(config.database, config.email)
    
    # Check visibility
    community = service.get_community(community_id)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    if community.visibility == "private":
        user_id = current_user.id if current_user else None
        if not user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authentication required")
        
        membership = service.get_user_membership(community_id, user_id)
        if not membership:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this community")
    
    if activity_date is None:
        activity_date = date.today()
    
    active_users = service.get_daily_active_users(community_id, activity_date)
    
    return {
        "community_id": community_id,
        "date": activity_date.isoformat(),
        "active_users": active_users,
        "total_activities": active_users,  # Simplified - could be more detailed
    }


# =============================================================================
# VOTING & ELECTION ENDPOINTS
# =============================================================================

@router.post("/{community_id}/vote", response_model=VoteResponse)
async def cast_vote(
    community_id: int,
    request: VoteRequest,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Cast a vote for community leader."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.cast_vote(
        community_id=community_id,
        voter_user_id=current_user.id,
        candidate_user_id=request.candidate_user_id,
    )
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return {"success": True, "message": "Vote cast successfully"}


@router.get("/{community_id}/election", response_model=dict)
async def get_election_status(
    community_id: int,
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get current election status and cycle information."""
    service = CommunityService(config.database, config.email)
    
    community = service.get_community(community_id)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    response = {
        "community_id": community_id,
        "threshold_reached": community.active_user_threshold_reached,
        "election_available": community.active_user_threshold_reached,
        "current_leader": None,
        "current_cycle_date": None,
        "has_user_voted": False,
    }
    
    if community.active_user_threshold_reached:
        cycle_date = service.get_current_election_cycle_date(community_id)
        response["current_cycle_date"] = cycle_date.isoformat() if cycle_date else None
        
        leader = service.get_current_leader(community_id)
        if leader:
            # Fetch leader username separately to avoid detached session issues
            leader_username = None
            if leader.user_id:
                from macro_mechanics.database.models import User
                from macro_mechanics.database.session import marketdata_session_scope
                try:
                    with marketdata_session_scope(config.database) as session:
                        user = session.query(User).filter(User.id == leader.user_id).first()
                        leader_username = user.username if user else None
                except Exception:
                    leader_username = None
            
            response["current_leader"] = {
                "user_id": leader.user_id,
                "username": leader_username,
                "term_start_date": leader.term_start_date.isoformat(),
                "term_end_date": leader.term_end_date.isoformat(),
                "vote_count": leader.vote_count,
            }
        
        if current_user and cycle_date:
            # Check if user has voted
            from macro_mechanics.database.session import marketdata_session_scope
            from macro_mechanics.database.models import CommunityVote
            
            with marketdata_session_scope(config.database) as session:
                from sqlalchemy import text
                session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
                
                vote = session.query(CommunityVote).filter(
                    CommunityVote.community_id == community_id,
                    CommunityVote.election_cycle_date == cycle_date,
                    CommunityVote.voter_user_id == current_user.id
                ).first()
                
                response["has_user_voted"] = vote is not None
                if vote:
                    response["user_vote"] = {
                        "candidate_user_id": vote.candidate_user_id,
                        "voted_at": vote.voted_at.isoformat(),
                    }
    
    return response


@router.get("/{community_id}/vote/results", response_model=ElectionResultsResponse)
async def get_election_results(
    community_id: int,
    cycle_date: Optional[date] = Query(None, description="Election cycle date (default: current)"),
    current_user: Optional[User] = Depends(optional_auth),
    config: Config = Depends(get_config),
):
    """Get election results for a specific cycle."""
    service = CommunityService(config.database, config.email)
    
    community = service.get_community(community_id)
    if not community:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Community not found")
    
    if not community.active_user_threshold_reached:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Elections not available yet")
    
    results = service.get_election_results(community_id, cycle_date)
    
    if "error" in results:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=results["error"])
    
    return results


# =============================================================================
# REPORTING ENDPOINTS
# =============================================================================

@router.post("/{community_id}/report", response_model=ReportUserResponse)
async def report_user(
    community_id: int,
    request: ReportUserRequest,
    current_user: User = Depends(get_current_active_user),
    config: Config = Depends(get_config),
):
    """Report a user to admin (leader only)."""
    service = CommunityService(config.database, config.email)
    
    success, error = service.report_user(
        community_id=community_id,
        reported_user_id=request.reported_user_id,
        reporter_user_id=current_user.id,
        reason=request.reason,
    )
    
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    
    return {"success": True, "message": "User reported successfully. Admin has been notified."}

