#!/bin/bash
set -e

# Always replace localhost/127.0.0.1 with host.docker.internal in DATABASE_MARKETDATA_URL
# This ensures Docker containers can access the database running on the Windows host

if [ -z "$DATABASE_MARKETDATA_URL" ] || [ "$DATABASE_MARKETDATA_URL" = "" ]; then
    # If not set, derive it from DATABASE_URL
    if [ -n "$DATABASE_URL" ] && [ "$DATABASE_URL" != "" ]; then
        export DATABASE_MARKETDATA_URL=$(echo "$DATABASE_URL" | sed 's/localhost/host.docker.internal/g' | sed 's/127.0.0.1/host.docker.internal/g')
        echo "✓ Derived DATABASE_MARKETDATA_URL from DATABASE_URL"
        echo "  Original: $DATABASE_URL"
        echo "  Derived:  $DATABASE_MARKETDATA_URL"
    else
        echo "✗ ERROR: Neither DATABASE_MARKETDATA_URL nor DATABASE_URL is set!"
        echo "  Please set DATABASE_MARKETDATA_URL in your .env file."
        exit 1
    fi
else
    # Replace localhost/127.0.0.1 with host.docker.internal if present
    ORIGINAL_URL="$DATABASE_MARKETDATA_URL"
    export DATABASE_MARKETDATA_URL=$(echo "$DATABASE_MARKETDATA_URL" | sed 's/localhost/host.docker.internal/g' | sed 's/127.0.0.1/host.docker.internal/g')
    if [ "$ORIGINAL_URL" != "$DATABASE_MARKETDATA_URL" ]; then
        echo "✓ Updated DATABASE_MARKETDATA_URL for Docker container access"
        echo "  Original: $ORIGINAL_URL"
        echo "  Updated:  $DATABASE_MARKETDATA_URL"
    else
        echo "✓ Using DATABASE_MARKETDATA_URL from environment"
    fi
fi

# Execute the main command
exec "$@"

