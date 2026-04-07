"""Community service layer with business logic."""

import re
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from sqlalchemy import func, and_, or_, desc, select
from sqlalchemy.orm import Session
from loguru import logger

from macro_mechanics.config import DatabaseSettings, EmailSettings
from macro_mechanics.database.models import (
    Community,
    CommunityMember,
    CommunityLeader,
    CommunityVote,
    CommunityActivity,
    User,
)
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.auth.email import send_email


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def generate_slug(name: str) -> str:
    """Generate URL-friendly slug from community name."""
    # Convert to lowercase
    slug = name.lower()
    # Replace spaces and underscores with hyphens
    slug = re.sub(r'[_\s]+', '-', slug)
    # Remove special characters, keep only alphanumeric and hyphens
    slug = re.sub(r'[^a-z0-9\-]', '', slug)
    # Remove consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    # Remove leading/trailing hyphens
    slug = slug.strip('-')
    # Limit length
    if len(slug) > 100:
        slug = slug[:100].rstrip('-')
    # Ensure it's not empty
    if not slug:
        slug = 'community'
    return slug


def make_slug_unique(session: Session, base_slug: str, schema: str) -> str:
    """Make a slug unique by appending a number if needed."""
    from sqlalchemy import text
    
    slug = base_slug
    counter = 1
    max_attempts = 1000
    
    while counter < max_attempts:
        result = session.execute(
            text(f"SELECT COUNT(*) FROM {schema}.communities WHERE slug = :slug"),
            {"slug": slug}
        ).scalar()
        
        if result == 0:
            return slug
        
        slug = f"{base_slug}-{counter}"
        counter += 1
    
    # Fallback: use timestamp
    timestamp = int(datetime.now(timezone.utc).timestamp())
    return f"{base_slug}-{timestamp}"


# ============================================================================
# COMMUNITY SERVICE
# ============================================================================

class CommunityService:
    """Service for managing communities, members, voting, and elections."""
    
    MAX_COMMUNITIES_PER_USER = 5
    ACTIVE_USER_THRESHOLD = 5
    ELECTION_CYCLE_DAYS = 7
    
    def __init__(self, settings: DatabaseSettings, email_settings: Optional[EmailSettings] = None):
        self.settings = settings
        self.email_settings = email_settings
        self.schema = settings.marketdata_schema
    
    # ========================================================================
    # COMMUNITY CRUD
    # ========================================================================
    
    def create_community(
        self,
        creator_id: int,
        name: str,
        description: Optional[str] = None,
        visibility: str = "public",
    ) -> Tuple[Community, str]:
        """
        Create a new community.
        
        Args:
            creator_id: User ID of creator
            name: Community name
            description: Optional description
            visibility: 'public' or 'private'
            
        Returns:
            Tuple of (Community, error_message)
            If error_message is not empty, Community will be None
        """
        with marketdata_session_scope(self.settings) as session:
            # Check user tier (intermediate required)
            creator = session.query(User).filter(User.id == creator_id).first()
            if not creator:
                return None, "Creator user not found"
            
            if creator.subscription_tier.lower() != "intermediate" and creator.subscription_tier.lower() != "premium":
                return None, "Only intermediate tier users can create communities"
            
            # Check creation limit
            existing_count = session.query(Community).filter(
                and_(
                    Community.creator_id == creator_id,
                    Community.is_active == True
                )
            ).count()
            
            if existing_count >= self.MAX_COMMUNITIES_PER_USER:
                return None, f"Maximum {self.MAX_COMMUNITIES_PER_USER} communities limit reached"
            
            # Generate unique slug
            base_slug = generate_slug(name)
            slug = make_slug_unique(session, base_slug, self.schema)
            
            # Create community
            community = Community(
                name=name,
                slug=slug,
                description=description,
                visibility=visibility,
                creator_id=creator_id,
                member_count=0,
                active_user_threshold_reached=False,
                is_active=True,
            )
            session.add(community)
            session.flush()  # Get the ID
            
            # Add creator as admin member
            member = CommunityMember(
                community_id=community.id,
                user_id=creator_id,
                role="admin",
                is_active=True,
            )
            session.add(member)
            
            # Update member count
            community.member_count = 1
            
            session.commit()
            session.refresh(community)
            # Access all column attributes to ensure they're loaded before expunging
            _ = (community.id, community.name, community.slug, community.description, community.visibility,
                 community.creator_id, community.member_count, community.active_user_threshold_reached,
                 community.is_active, community.created_at, community.updated_at)
            session.expunge(community)
            
            logger.info(f"Community created: {community.name} (id={community.id}) by user {creator_id}")
            return community, ""
    
    def get_community(self, community_id: int) -> Optional[Community]:
        """Get community by ID."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if community:
                # Access all column attributes to ensure they're loaded before expunging
                _ = (community.id, community.name, community.slug, community.description, community.visibility,
                     community.creator_id, community.member_count, community.active_user_threshold_reached,
                     community.is_active, community.created_at, community.updated_at)
                session.expunge(community)
            return community
    
    def get_community_by_slug(self, slug: str) -> Optional[Community]:
        """Get community by slug."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.slug == slug).first()
            if community:
                # Access all column attributes to ensure they're loaded before expunging
                _ = (community.id, community.name, community.slug, community.description, community.visibility,
                     community.creator_id, community.member_count, community.active_user_threshold_reached,
                     community.is_active, community.created_at, community.updated_at)
                session.expunge(community)
            return community
    
    def list_communities(
        self,
        user_id: Optional[int] = None,
        visibility: Optional[str] = None,
        include_private_for_user: bool = True,
    ) -> List[Community]:
        """
        List communities.
        
        Args:
            user_id: If provided, include user's communities (even if private)
            visibility: Filter by visibility ('public' or 'private')
            include_private_for_user: If user_id provided, include private communities user is member of
        """
        with marketdata_session_scope(self.settings) as session:
            query = session.query(Community).filter(Community.is_active == True)
            
            if visibility:
                query = query.filter(Community.visibility == visibility)
            elif user_id and include_private_for_user:
                # Include public communities OR private communities user is member of
                member_community_ids = select(CommunityMember.community_id).where(
                    and_(
                        CommunityMember.user_id == user_id,
                        CommunityMember.is_active == True
                    )
                ).scalar_subquery()
                
                query = query.filter(
                    or_(
                        Community.visibility == "public",
                        Community.id.in_(member_community_ids)
                    )
                )
            else:
                # Only public if no user_id
                query = query.filter(Community.visibility == "public")
            
            communities = query.order_by(desc(Community.created_at)).all()
            # Access all column attributes to ensure they're loaded before expunging
            for comm in communities:
                _ = (comm.id, comm.name, comm.slug, comm.description, comm.visibility,
                     comm.creator_id, comm.member_count, comm.active_user_threshold_reached,
                     comm.is_active, comm.created_at, comm.updated_at)
                session.expunge(comm)
            return communities
    
    def update_community(
        self,
        community_id: int,
        user_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        visibility: Optional[str] = None,
    ) -> Tuple[Optional[Community], str]:
        """Update community (admin/leader only)."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return None, "Community not found"
            
            # Check permissions
            can_manage = self._can_manage_community(session, community_id, user_id)
            if not can_manage:
                return None, "You don't have permission to manage this community"
            
            # Update fields
            if name is not None and name != community.name:
                # Generate new slug if name changed
                base_slug = generate_slug(name)
                community.slug = make_slug_unique(session, base_slug, self.schema)
                community.name = name
            
            if description is not None:
                community.description = description
            
            if visibility is not None:
                if visibility not in ["public", "private"]:
                    return None, "Visibility must be 'public' or 'private'"
                community.visibility = visibility
            
            community.updated_at = datetime.now(timezone.utc)
            session.commit()
            session.refresh(community)
            
            logger.info(f"Community updated: {community.name} (id={community.id}) by user {user_id}")
            return community, ""
    
    def delete_community(self, community_id: int, user_id: int) -> Tuple[bool, str]:
        """Delete community (creator/admin only)."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return False, "Community not found"
            
            # Check permissions (creator or admin member)
            is_creator = community.creator_id == user_id
            is_admin = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == user_id,
                    CommunityMember.role == "admin",
                    CommunityMember.is_active == True
                )
            ).first() is not None
            
            if not (is_creator or is_admin):
                return False, "Only the creator or an admin can delete the community"
            
            # Soft delete
            community.is_active = False
            community.updated_at = datetime.now(timezone.utc)
            session.commit()
            
            logger.info(f"Community deleted: {community.name} (id={community_id}) by user {user_id}")
            return True, ""
    
    # ========================================================================
    # MEMBERSHIP
    # ========================================================================
    
    def join_community(self, community_id: int, user_id: int) -> Tuple[bool, str]:
        """Join a community."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(
                and_(
                    Community.id == community_id,
                    Community.is_active == True
                )
            ).first()
            
            if not community:
                return False, "Community not found"
            
            user = session.query(User).filter(User.id == user_id).first()
            if not user:
                return False, "User not found"
            
            # Check if already a member
            existing = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == user_id
                )
            ).first()
            
            if existing:
                if existing.is_active:
                    return False, "You are already a member of this community"
                else:
                    # Reactivate
                    existing.is_active = True
                    existing.joined_at = datetime.now(timezone.utc)
                    existing.role = "member"  # Reset to member
                    community.member_count += 1
                    session.commit()
                    logger.info(f"User {user_id} rejoined community {community_id}")
                    return True, ""
            
            # Check visibility for free tier users
            if user.subscription_tier.lower() == "free" and community.visibility == "private":
                return False, "Free tier users can only join public communities"
            
            # Create membership
            member = CommunityMember(
                community_id=community_id,
                user_id=user_id,
                role="member",
                is_active=True,
            )
            session.add(member)
            community.member_count += 1
            session.commit()
            
            logger.info(f"User {user_id} joined community {community_id}")
            return True, ""
    
    def leave_community(self, community_id: int, user_id: int) -> Tuple[bool, str]:
        """Leave a community."""
        with marketdata_session_scope(self.settings) as session:
            member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not member:
                return False, "You are not a member of this community"
            
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return False, "Community not found"
            
            # Can't leave if you're the creator (could implement creator transfer later)
            if community.creator_id == user_id:
                return False, "Community creator cannot leave. Delete the community instead."
            
            # Soft delete membership
            member.is_active = False
            community.member_count = max(0, community.member_count - 1)
            session.commit()
            
            logger.info(f"User {user_id} left community {community_id}")
            return True, ""
    
    def get_members(self, community_id: int, include_inactive: bool = False) -> List[CommunityMember]:
        """Get all members of a community."""
        with marketdata_session_scope(self.settings) as session:
            query = session.query(CommunityMember).filter(
                CommunityMember.community_id == community_id
            )
            
            if not include_inactive:
                query = query.filter(CommunityMember.is_active == True)
            
            members = query.order_by(CommunityMember.joined_at).all()
            # Access all column attributes to ensure they're loaded before expunging
            for member in members:
                _ = (member.id, member.community_id, member.user_id, member.role,
                     member.joined_at, member.last_active_at, member.is_active)
                session.expunge(member)
            return members
    
    def get_user_membership(self, community_id: int, user_id: int) -> Optional[CommunityMember]:
        """Get user's membership in a community."""
        with marketdata_session_scope(self.settings) as session:
            membership = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            if membership:
                # Access all column attributes to ensure they're loaded before expunging
                _ = (membership.id, membership.community_id, membership.user_id, membership.role,
                     membership.joined_at, membership.last_active_at, membership.is_active)
                session.expunge(membership)
            return membership
            if membership:
                # Access all column attributes to ensure they're loaded before expunging
                _ = (membership.id, membership.community_id, membership.user_id, membership.role,
                     membership.joined_at, membership.last_active_at, membership.is_active)
                session.expunge(membership)
            return membership
    
    def remove_member(self, community_id: int, target_user_id: int, admin_user_id: int) -> Tuple[bool, str]:
        """Remove a member (admin only)."""
        with marketdata_session_scope(self.settings) as session:
            # Check admin permissions
            admin_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == admin_user_id,
                    CommunityMember.role.in_(["admin", "leader"]),
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not admin_member:
                return False, "You don't have permission to remove members"
            
            target_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == target_user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not target_member:
                return False, "User is not a member of this community"
            
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return False, "Community not found"
            
            # Can't remove creator
            if community.creator_id == target_user_id:
                return False, "Cannot remove community creator"
            
            # Soft delete
            target_member.is_active = False
            community.member_count = max(0, community.member_count - 1)
            session.commit()
            
            logger.info(f"User {target_user_id} removed from community {community_id} by admin {admin_user_id}")
            return True, ""
    
    # ========================================================================
    # PERMISSION CHECKS
    # ========================================================================
    
    def _can_manage_community(self, session: Session, community_id: int, user_id: int) -> bool:
        """Check if user can manage community (before threshold: creator, after: leader/admin)."""
        community = session.query(Community).filter(Community.id == community_id).first()
        if not community:
            return False
        
        # Before threshold: only creator
        if not community.active_user_threshold_reached:
            return community.creator_id == user_id
        
        # After threshold: leader or admin
        member = session.query(CommunityMember).filter(
            and_(
                CommunityMember.community_id == community_id,
                CommunityMember.user_id == user_id,
                CommunityMember.role.in_(["admin", "leader"]),
                CommunityMember.is_active == True
            )
        ).first()
        
        return member is not None
    
    # ========================================================================
    # ACTIVITY TRACKING
    # ========================================================================
    
    def record_activity(
        self,
        community_id: int,
        user_id: int,
        activity_type: str = "page_view",
    ) -> None:
        """Record user activity in a community."""
        with marketdata_session_scope(self.settings) as session:
            today = date.today()
            
            # Upsert activity record
            activity = session.query(CommunityActivity).filter(
                and_(
                    CommunityActivity.community_id == community_id,
                    CommunityActivity.user_id == user_id,
                    CommunityActivity.activity_date == today,
                    CommunityActivity.activity_type == activity_type
                )
            ).first()
            
            if activity:
                activity.activity_count += 1
                activity.last_activity_at = datetime.now(timezone.utc)
            else:
                activity = CommunityActivity(
                    community_id=community_id,
                    user_id=user_id,
                    activity_date=today,
                    activity_type=activity_type,
                    activity_count=1,
                )
                session.add(activity)
            
            # Update member's last_active_at
            member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            
            if member:
                member.last_active_at = datetime.now(timezone.utc)
            
            session.commit()
            
            # Check if threshold reached (in background, don't block)
            # We'll check this on-demand or via background job
    
    def check_and_update_active_user_threshold(self, community_id: int) -> bool:
        """
        Check if community reached active user threshold and update flag.
        
        Returns:
            True if threshold just reached (was False, now True), False otherwise
        """
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community or community.active_user_threshold_reached:
                return False
            
            today = date.today()
            
            # Count distinct active users today
            active_count = session.query(func.count(func.distinct(CommunityActivity.user_id))).filter(
                and_(
                    CommunityActivity.community_id == community_id,
                    CommunityActivity.activity_date == today
                )
            ).scalar()
            
            if active_count >= self.ACTIVE_USER_THRESHOLD:
                community.active_user_threshold_reached = True
                community.updated_at = datetime.now(timezone.utc)
                session.commit()
                logger.info(f"Community {community_id} reached active user threshold ({active_count} users)")
                return True
            
            return False
    
    def get_daily_active_users(self, community_id: int, activity_date: Optional[date] = None) -> int:
        """Get count of daily active users for a specific date (default: today)."""
        if activity_date is None:
            activity_date = date.today()
        
        with marketdata_session_scope(self.settings) as session:
            return session.query(func.count(func.distinct(CommunityActivity.user_id))).filter(
                and_(
                    CommunityActivity.community_id == community_id,
                    CommunityActivity.activity_date == activity_date
                )
            ).scalar()
    
    # ========================================================================
    # VOTING & ELECTIONS
    # ========================================================================
    
    def get_current_leader(self, community_id: int) -> Optional[CommunityLeader]:
        """Get current active leader of a community."""
        with marketdata_session_scope(self.settings) as session:
            leader = session.query(CommunityLeader).filter(
                and_(
                    CommunityLeader.community_id == community_id,
                    CommunityLeader.is_active == True
                )
            ).first()
            if leader:
                # Access all column attributes to ensure they're loaded before expunging
                _ = (leader.id, leader.community_id, leader.user_id, leader.term_start_date,
                     leader.term_end_date, leader.vote_count, leader.is_active)
                session.expunge(leader)
            return leader
    
    def get_current_election_cycle_date(self, community_id: int) -> Optional[date]:
        """
        Get the start date of the current election cycle.
        
        Returns:
            Start date of current cycle, or None if no cycle active
        """
        community = self.get_community(community_id)
        if not community or not community.active_user_threshold_reached:
            return None
        
        leader = self.get_current_leader(community_id)
        if leader:
            # Next cycle starts when current term ends
            return leader.term_end_date
        
        # No leader yet - first election should start at next 7-day cycle boundary
        # For now, return today's date aligned to 7-day cycles
        # (In production, you might want a more sophisticated alignment)
        today = date.today()
        # Align to Monday (or any day you prefer for cycle start)
        days_since_monday = today.weekday()
        cycle_start = today - timedelta(days=days_since_monday)
        return cycle_start
    
    def cast_vote(
        self,
        community_id: int,
        voter_user_id: int,
        candidate_user_id: int,
    ) -> Tuple[bool, str]:
        """Cast a vote for community leader."""
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return False, "Community not found"
            
            if not community.active_user_threshold_reached:
                return False, "Voting is not available until community reaches 5+ daily active users"
            
            # Check voter is active member
            voter_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == voter_user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not voter_member:
                return False, "You must be an active member to vote"
            
            # Check candidate is active member
            candidate_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == candidate_user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not candidate_member:
                return False, "Candidate must be an active member"
            
            # Get current election cycle date
            cycle_date = self.get_current_election_cycle_date(community_id)
            if not cycle_date:
                return False, "No active election cycle"
            
            # Check if already voted in this cycle
            existing_vote = session.query(CommunityVote).filter(
                and_(
                    CommunityVote.community_id == community_id,
                    CommunityVote.election_cycle_date == cycle_date,
                    CommunityVote.voter_user_id == voter_user_id
                )
            ).first()
            
            if existing_vote:
                # Update vote
                existing_vote.candidate_user_id = candidate_user_id
                existing_vote.voted_at = datetime.now(timezone.utc)
            else:
                # Create new vote
                vote = CommunityVote(
                    community_id=community_id,
                    election_cycle_date=cycle_date,
                    candidate_user_id=candidate_user_id,
                    voter_user_id=voter_user_id,
                )
                session.add(vote)
            
            session.commit()
            logger.info(f"Vote cast: user {voter_user_id} voted for {candidate_user_id} in community {community_id}")
            return True, ""
    
    def get_election_results(self, community_id: int, cycle_date: Optional[date] = None) -> Dict:
        """Get election results for a specific cycle."""
        if cycle_date is None:
            cycle_date = self.get_current_election_cycle_date(community_id)
            if not cycle_date:
                return {"error": "No active election cycle"}
        
        with marketdata_session_scope(self.settings) as session:
            # Count votes per candidate
            results = session.query(
                CommunityVote.candidate_user_id,
                func.count(CommunityVote.id).label('vote_count')
            ).filter(
                and_(
                    CommunityVote.community_id == community_id,
                    CommunityVote.election_cycle_date == cycle_date
                )
            ).group_by(CommunityVote.candidate_user_id).all()
            
            return {
                "cycle_date": cycle_date.isoformat(),
                "candidates": [
                    {"user_id": r.candidate_user_id, "vote_count": r.vote_count}
                    for r in results
                ],
                "total_votes": sum(r.vote_count for r in results)
            }
    
    def process_election(self, community_id: int) -> Tuple[Optional[CommunityLeader], str]:
        """
        Process election and select winner (should be called at end of cycle).
        
        Returns:
            Tuple of (new_leader, error_message)
        """
        with marketdata_session_scope(self.settings) as session:
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return None, "Community not found"
            
            if not community.active_user_threshold_reached:
                return None, "Community has not reached threshold for elections"
            
            # Get current leader's term end date
            current_leader = session.query(CommunityLeader).filter(
                and_(
                    CommunityLeader.community_id == community_id,
                    CommunityLeader.is_active == True
                )
            ).first()
            
            if current_leader and current_leader.term_end_date > date.today():
                return None, f"Current term has not ended (ends {current_leader.term_end_date})"
            
            # Get election cycle date (use term_end_date of current leader, or calculate)
            if current_leader:
                cycle_date = current_leader.term_end_date - timedelta(days=self.ELECTION_CYCLE_DAYS)
            else:
                # First election - use aligned cycle start
                today = date.today()
                days_since_monday = today.weekday()
                cycle_date = today - timedelta(days=days_since_monday)
            
            # Get results
            results = session.query(
                CommunityVote.candidate_user_id,
                func.count(CommunityVote.id).label('vote_count')
            ).filter(
                and_(
                    CommunityVote.community_id == community_id,
                    CommunityVote.election_cycle_date == cycle_date
                )
            ).group_by(CommunityVote.candidate_user_id).order_by(
                desc('vote_count'),
                CommunityVote.candidate_user_id  # Tiebreaker: lower user_id wins
            ).all()
            
            if not results:
                return None, "No votes cast in this election cycle"
            
            winner_user_id = results[0].candidate_user_id
            winner_vote_count = results[0].vote_count
            
            # Deactivate current leader
            if current_leader:
                current_leader.is_active = False
            
            # Create new leader
            term_start = date.today()
            term_end = term_start + timedelta(days=self.ELECTION_CYCLE_DAYS)
            
            new_leader = CommunityLeader(
                community_id=community_id,
                user_id=winner_user_id,
                term_start_date=term_start,
                term_end_date=term_end,
                vote_count=winner_vote_count,
                is_active=True,
            )
            session.add(new_leader)
            
            # Update member role to leader (remove old leader role, add new)
            if current_leader:
                old_leader_member = session.query(CommunityMember).filter(
                    and_(
                        CommunityMember.community_id == community_id,
                        CommunityMember.user_id == current_leader.user_id,
                        CommunityMember.is_active == True
                    )
                ).first()
                if old_leader_member:
                    old_leader_member.role = "member"
            
            new_leader_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == winner_user_id,
                    CommunityMember.is_active == True
                )
            ).first()
            if new_leader_member:
                new_leader_member.role = "leader"
            
            session.commit()
            session.refresh(new_leader)
            
            logger.info(f"Election processed for community {community_id}: user {winner_user_id} elected with {winner_vote_count} votes")
            return new_leader, ""
    
    # ========================================================================
    # REPORTING
    # ========================================================================
    
    def report_user(
        self,
        community_id: int,
        reported_user_id: int,
        reporter_user_id: int,
        reason: str,
    ) -> Tuple[bool, str]:
        """
        Report a user to admin (leader only).
        
        Sends email to admin@asanee.ai.
        """
        with marketdata_session_scope(self.settings) as session:
            # Check reporter is leader
            reporter_member = session.query(CommunityMember).filter(
                and_(
                    CommunityMember.community_id == community_id,
                    CommunityMember.user_id == reporter_user_id,
                    CommunityMember.role == "leader",
                    CommunityMember.is_active == True
                )
            ).first()
            
            if not reporter_member:
                return False, "Only community leaders can report users"
            
            community = session.query(Community).filter(Community.id == community_id).first()
            if not community:
                return False, "Community not found"
            
            reported_user = session.query(User).filter(User.id == reported_user_id).first()
            if not reported_user:
                return False, "Reported user not found"
            
            reporter_user = session.query(User).filter(User.id == reporter_user_id).first()
            if not reporter_user:
                return False, "Reporter user not found"
            
            # Send email to admin
            if self.email_settings:
                admin_email = "admin@asanee.ai"
                subject = f"User Report - Community: {community.name}"
                html_body = f"""
                <h2>User Report</h2>
                <p><strong>Community:</strong> {community.name} (ID: {community.id})</p>
                <p><strong>Reported User:</strong> {reported_user.username} ({reported_user.email})</p>
                <p><strong>Reporter (Leader):</strong> {reporter_user.username} ({reporter_user.email})</p>
                <p><strong>Reason:</strong></p>
                <p>{reason}</p>
                <p><strong>Reported At:</strong> {datetime.now(timezone.utc).isoformat()}</p>
                """
                
                try:
                    import asyncio
                    asyncio.run(send_email(self.email_settings, admin_email, subject, html_body))
                    logger.info(f"User {reported_user_id} reported by leader {reporter_user_id} in community {community_id}")
                    return True, ""
                except Exception as e:
                    logger.error(f"Failed to send report email: {e}")
                    return False, f"Failed to send report: {str(e)}"
            else:
                logger.warning("Email settings not configured - cannot send report")
                return False, "Email configuration not available"
