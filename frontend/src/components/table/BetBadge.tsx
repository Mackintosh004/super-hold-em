import React from 'react';
import './BetBadge.css';

export const BetBadge: React.FC<{ amount?: number; className?: string }> = ({ amount, className }) => {
  if (!amount || amount <= 0) return null;
  return <div className={`bet-badge ${className ?? ''}`}>{amount}</div>;
};
