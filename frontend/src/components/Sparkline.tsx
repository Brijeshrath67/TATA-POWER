import React from 'react';

interface SparklineProps {
  color: string;
  points?: string;
}

export const Sparkline: React.FC<SparklineProps> = ({
  color,
  points = '0,24 14,20 26,22 40,14 54,16 68,8 84,11 100,4',
}) => (
  <svg viewBox="0 0 100 28" className="h-7 w-24 overflow-visible" fill="none">
    <defs>
      <linearGradient id={`grad-${color.replace('#', '')}`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor={color} stopOpacity="0.35" />
        <stop offset="100%" stopColor={color} stopOpacity="0.0" />
      </linearGradient>
    </defs>
    <polygon
      points={`0,28 ${points} 100,28`}
      fill={`url(#grad-${color.replace('#', '')})`}
    />
    <polyline
      points={points}
      stroke={color}
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);
