"""Custom fields for LODES that require mathematical operations.

This module defines derived fields that are computed from LODES (LEHD Origin-Destination
Employment Statistics) data using custom mathematical operations. LODES provides
workplace counts and worker residence/workplace data.

Note: LODES data is derived from state unemployment insurance records and federal
administrative data, providing detailed workplace and residence employment data.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd


def compute_workplace_density(
    workplaces_total: pd.Series,
    area: pd.Series,
) -> pd.Series:
    """Compute workplace density (workplaces per square mile/km).
    
    Args:
        workplaces_total: Total number of workplaces
        area: Area in square miles or square kilometers
        
    Returns:
        Workplace density (workplaces per unit area)
    """
    return workplaces_total / area


def compute_workplace_concentration_ratio(
    workplaces_total: pd.Series,
    population16plus: pd.Series,
) -> pd.Series:
    """Compute workplaces-to-working-age-population ratio.
    
    This ratio indicates the balance between workplaces and potential workers.
    A ratio > 1 means more workplaces than working-age residents (in-commuting).
    A ratio < 1 means more residents than workplaces (out-commuting).
    
    Args:
        workplaces_total: Total number of workplaces
        population16plus: Population aged 16 and over
        
    Returns:
        Workplaces-to-working-age-population ratio
    """
    return workplaces_total / population16plus


def compute_income_segment_share(
    workplaces_income_segment: pd.Series,
    workplaces_total: pd.Series,
) -> pd.Series:
    """Compute the share of workplaces in a specific income segment.
    
    Args:
        workplaces_income_segment: Number of workplaces in a specific income segment
                             (low, mid, or high)
        workplaces_total: Total number of workplaces
        
    Returns:
        Share of workplaces in the segment (0-1)
    """
    return workplaces_income_segment / workplaces_total


def compute_age_segment_share(
    workplaces_age_segment: pd.Series,
    workplaces_total: pd.Series,
) -> pd.Series:
    """Compute the share of workplaces held by a specific age segment.
    
    Args:
        workplaces_age_segment: Number of workplaces held by a specific age segment
                          (young, prime, or older)
        workplaces_total: Total number of workplaces
        
    Returns:
        Share of workplaces in the age segment (0-1)
    """
    return workplaces_age_segment / workplaces_total


def compute_mean_workplace_income(
    workplaces_income_low: Optional[pd.Series] = None,
    workplaces_income_mid: Optional[pd.Series] = None,
    workplaces_income_high: Optional[pd.Series] = None,
    workplaces_total: Optional[pd.Series] = None,
) -> pd.Series:
    """Estimate mean workplace income from income segment counts.
    
    This is an approximation since we don't have actual income values for each
    segment. We use representative values for each segment.
    
    Args:
        workplaces_income_low: Number of workplaces in low income segment (CE01)
        workplaces_income_mid: Number of workplaces in mid income segment (CE02)
        workplaces_income_high: Number of workplaces in high income segment (CE03)
        workplaces_total: Total number of workplaces (for validation)
        
    Returns:
        Approximate mean workplace income
        
    Note:
        This uses approximate income thresholds:
        - Low: $0-$1,250/month
        - Mid: $1,250-$3,333/month  
        - High: $3,333+/month
        Annualized: Low ~$15k, Mid ~$30k, High ~$60k
    """
    # Representative annual income for each segment (approximate)
    income_low = 15000  # $15k/year
    income_mid = 30000   # $30k/year
    income_high = 60000  # $60k/year
    
    total_income = 0.0
    total_workplaces = 0
    
    if workplaces_income_low is not None:
        total_income += workplaces_income_low * income_low
        total_workplaces += workplaces_income_low
    
    if workplaces_income_mid is not None:
        total_income += workplaces_income_mid * income_mid
        total_workplaces += workplaces_income_mid
    
    if workplaces_income_high is not None:
        total_income += workplaces_income_high * income_high
        total_workplaces += workplaces_income_high
    
    if total_workplaces == 0:
        raise ValueError("No workplace data available to compute mean workplace income")
    
    return total_income / total_workplaces


def compute_worker_age_ratio(
    workplaces_age_young: pd.Series,
    workplaces_age_prime: pd.Series,
    workplaces_age_older: pd.Series,
) -> dict:
    """Compute ratios of workplaces across different age groups.
    
    Args:
        workplaces_age_young: Number of workplaces held by young workers (CA01)
        workplaces_age_prime: Number of workplaces held by prime-age workers (CA02)
        workplaces_age_older: Number of workplaces held by older workers (CA03)
        
    Returns:
        Dictionary with ratios:
        - young_to_prime: Ratio of young to prime-age workers
        - older_to_prime: Ratio of older to prime-age workers
        - young_to_older: Ratio of young to older workers
    """
    return {
        'young_to_prime': workplaces_age_young / workplaces_age_prime,
        'older_to_prime': workplaces_age_older / workplaces_age_prime,
        'young_to_older': workplaces_age_young / workplaces_age_older,
    }
