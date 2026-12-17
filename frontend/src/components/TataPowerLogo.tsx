import React from 'react';

interface TataPowerLogoProps {
  variant?: 'icon' | 'full' | 'stacked';
  className?: string;
}

/** Exact Tata Power logo extracted with transparent background. */
export const TataPowerLogo: React.FC<TataPowerLogoProps> = ({
  variant = 'full',
  className = '',
}) => {
  if (variant === 'icon') {
    return (
      <img
        src="/tata-power-icon.png"
        alt="Tata Power"
        className={`h-8 w-auto object-contain ${className}`}
      />
    );
  }

  if (variant === 'stacked') {
    return (
      <img
        src="/tata-power-logo.png"
        alt="Tata Power"
        className={`h-36 w-auto object-contain brightness-125 contrast-110 ${className}`}
      />
    );
  }

  return (
    <div className={`inline-flex items-center gap-3 ${className}`}>
      <div className="rounded-xl bg-white/95 px-2.5 py-1.5 shadow-sm">
        <img
          src="/tata-power-logo.png"
          alt="Tata Power"
          className="h-9 w-auto object-contain"
        />
      </div>
    </div>
  );
};
