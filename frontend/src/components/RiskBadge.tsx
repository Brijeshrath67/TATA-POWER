import React from 'react';
import type { RiskCategory } from '../types';

const STYLES: Record<RiskCategory, string> = {
  Critical: 'bg-[#FEE2E2] text-[#DC2626] border-[#FCA5A5]',
  High: 'bg-[#FEF3C7] text-[#D97706] border-[#FCD34D]',
  Medium: 'bg-[#E0F2FE] text-[#0284C7] border-[#7DD3FC]',
  Low: 'bg-[#D1FAE5] text-[#059669] border-[#6EE7B7]',
};

export const RiskBadge: React.FC<{ category: RiskCategory; size?: 'sm' | 'md' }> = ({
  category,
  size = 'sm',
}) => {
  const pad = size === 'md' ? 'px-3 py-1 text-xs' : 'px-2.5 py-0.5 text-[11px]';
  return (
    <span
      className={`inline-flex items-center rounded-full border font-semibold tracking-wide ${pad} ${STYLES[category]}`}
    >
      {category}
    </span>
  );
};
