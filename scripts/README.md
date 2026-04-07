# Admin Scripts

Utility scripts for managing the application.

## grant_premium_access.py

Grant premium access to users without going through the payment system.

### Usage Examples

```bash
# Grant 30 days premium access (default)
python scripts/grant_premium_access.py --email user@example.com

# Grant 90 days premium access
python scripts/grant_premium_access.py --email user@example.com --days 90

# Grant permanent premium access (no expiry)
python scripts/grant_premium_access.py --email user@example.com --permanent

# Use username instead of email
python scripts/grant_premium_access.py --username myuser

# Dry run (see what would change without making changes)
python scripts/grant_premium_access.py --email user@example.com --dry-run

# List all users
python scripts/grant_premium_access.py --list

# Search for users
python scripts/grant_premium_access.py --list --search "john"
```

### Options

- `--email EMAIL`: User email address
- `--username USERNAME`: Username (alternative to email)
- `--days DAYS`: Number of days for premium access (default: 30)
- `--permanent`: Grant permanent premium access (no expiry)
- `--dry-run`: Show what would be changed without making changes
- `--list`: List all users
- `--search TERM`: Search term for listing users (used with --list)

### Examples

**Grant premium to a beta tester:**
```bash
python scripts/grant_premium_access.py --email betatester@example.com --days 90
```

**Grant permanent premium to a special user:**
```bash
python scripts/grant_premium_access.py --email special@example.com --permanent
```

**Check what would happen before making changes:**
```bash
python scripts/grant_premium_access.py --email user@example.com --dry-run
```

**Find a user's email:**
```bash
python scripts/grant_premium_access.py --list --search "john"
```

