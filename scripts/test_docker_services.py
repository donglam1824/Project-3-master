"""
Quick Docker Test Script
Kiểm tra connection đến các services trong Docker
"""

import sys
import time

def test_postgres():
    """Test PostgreSQL connection"""
    try:
        from database import db_manager
        from sqlalchemy import text
        db_manager.init_postgres()
        with db_manager.get_postgres_session() as session:
            result = session.execute(text("SELECT 1")).scalar()
        print("✅ PostgreSQL: Connected")
        return True
    except Exception as e:
        print(f"❌ PostgreSQL: {e}")
        return False

def test_timescale():
    """Test TimescaleDB connection"""
    try:
        from database import db_manager
        from sqlalchemy import text
        db_manager.init_timescale()
        with db_manager.get_timescale_session() as session:
            result = session.execute(text("SELECT 1")).scalar()
        print("✅ TimescaleDB: Connected")
        return True
    except Exception as e:
        print(f"❌ TimescaleDB: {e}")
        return False

def test_redis():
    """Test Redis connection"""
    try:
        from database import db_manager
        redis = db_manager.get_redis()
        redis.ping()
        print("✅ Redis: Connected")
        return True
    except Exception as e:
        print(f"❌ Redis: {e}")
        return False

def main():
    print("=" * 60)
    print("🧪 Testing Docker Services Connections")
    print("=" * 60)
    
    # Wait a bit for services to be ready
    print("\n⏳ Waiting for services to be ready...")
    time.sleep(3)
    
    print("\n📋 Running connection tests:\n")
    
    results = []
    results.append(("PostgreSQL", test_postgres()))
    results.append(("TimescaleDB", test_timescale()))
    results.append(("Redis", test_redis()))
    
    print("\n" + "=" * 60)
    print("📊 Test Summary:")
    print("=" * 60)
    
    all_passed = all(r[1] for r in results)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{name:20s} {status}")
    
    print("=" * 60)
    
    if all_passed:
        print("✅ All services are ready!")
        return 0
    else:
        print("❌ Some services failed. Check logs above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
