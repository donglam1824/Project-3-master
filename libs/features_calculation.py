def calculate_trust_score(features: dict) -> float:
    """Trust score (0-100) based on ratings."""
    total = features['total_ratings']
    if total == 0:
        return 50.0  # Neutral for new shops
    
    # Good ratio
    good_ratio = features['rating_good'] / total
    bad_ratio = features['rating_bad'] / total
    
    # Weighted calculation
    rating_component = features['rating_star'] * 20  # Max 100
    ratio_component = (good_ratio - bad_ratio) * 50 + 50  # Scale to 0-100
    
    # Volume penalty for low sample size
    volume_weight = min(total / 100, 1.0)  # Full weight at 100+ ratings
    
    return (rating_component * 0.6 + ratio_component * 0.4) * volume_weight


def calculate_service_score(features: dict) -> float:
    """Service quality score (0-100)."""
    # Response quality (0-100)
    response_score = features['response_rate']
    
    # Preparation time (faster = better)
    # 1 day = 86400s, penalize if > 2 days
    prep_penalty = min(features['preparation_time'] / 172800, 1.0) * 30
    
    # Cancellation penalty (each % reduces 2 points)
    cancel_penalty = features['cancellation_rate'] * 2
    
    # Fulfillment warning (major penalty)
    fulfillment_penalty = 20 if features['show_low_fulfillment_warning'] else 0
    
    base_score = 100
    return max(0, base_score - prep_penalty - cancel_penalty - fulfillment_penalty)


def calculate_overall_score(features: dict) -> float:
    """Weighted overall score for ranking (0-100)."""
    weights = {
        'trust': 0.40,
        'service': 0.30,
        'popularity': 0.15,
        'verification': 0.10,
        'activity': 0.05
    }
    
    # Popularity score (log scale for follower count)
    import math
    popularity = min(math.log10(max(features['follower_count'], 1)) / 6 * 100, 100)
    
    # Verification score
    verification = (
        (50 if features['is_verified'] else 0) +
        (30 if features['is_official'] else 0) +
        (20 if features['is_preferred_plus'] else 0)
    )
    
    # Activity score (penalize inactive)
    activity = 0 if features['is_semi_inactive'] else 100
    activity -= features['warning']  # Deduct warning points
    
    overall = (
        features['trust_score'] * weights['trust'] +
        features['service_score'] * weights['service'] +
        popularity * weights['popularity'] +
        verification * weights['verification'] +
        max(activity, 0) * weights['activity']
    )
    
    return round(overall, 2)


def assess_risk_level(features: dict) -> str:
    """Categorize shop risk: LOW, MEDIUM, HIGH."""
    red_flags = 0
    
    if features['cancellation_rate'] > 10:
        red_flags += 2
    if features['rating_star'] < 4.0:
        red_flags += 2
    if features['show_low_fulfillment_warning']:
        red_flags += 2
    if features['is_semi_inactive']:
        red_flags += 1
    if features['warning'] > 50:
        red_flags += 1
    if features['total_ratings'] < 10:
        red_flags += 1
    
    if red_flags >= 5:
        return 'HIGH'
    elif red_flags >= 2:
        return 'MEDIUM'
    else:
        return 'LOW'


def calculate_shop_age(ctime: int) -> int:
    """Calculate shop age in days."""
    from datetime import datetime
    if ctime == 0:
        return 0
    created = datetime.fromtimestamp(ctime)
    return (datetime.now() - created).days


def calculate_days_since(timestamp: int) -> int:
    """Calculate days since timestamp."""
    from datetime import datetime
    if timestamp == 0:
        return 999999  # Very old
    event = datetime.fromtimestamp(timestamp)
    return (datetime.now() - event).days