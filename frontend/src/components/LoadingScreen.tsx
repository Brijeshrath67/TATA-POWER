import React from 'react';
import { TataPowerLogo } from './TataPowerLogo';

interface LoadingScreenProps {
  fadingOut?: boolean;
  subtitle?: string;
}

export const LoadingScreen: React.FC<LoadingScreenProps> = ({
  fadingOut = false,
  subtitle = 'Initializing Predictive Maintenance Intelligence...',
}) => {
  return (
    <div
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#F4F6F9] transition-opacity duration-500 ${
        fadingOut ? 'pointer-events-none opacity-0' : 'opacity-100'
      }`}
    >
      <div className="relative flex flex-col items-center">
        <div className="flex flex-col items-center rounded-2xl border border-[#E2E8F0] bg-white px-10 py-8 shadow-sm">
          <TataPowerLogo variant="stacked" className="!brightness-100 !contrast-100 h-36 w-auto" />
        </div>

        <div className="mt-6 h-1 w-56 overflow-hidden rounded-full bg-[#E2E8F0]">
          <div className="h-full w-1/2 animate-[loadingBar_1.2s_ease-in-out_infinite] rounded-full bg-[#0B3B75]" />
        </div>

        <p className="mt-3 text-xs font-medium tracking-wider uppercase text-[#64748B]">
          {subtitle}
        </p>
      </div>

      <style>{`
        @keyframes loadingBar {
          0% { transform: translateX(-100%); }
          100% { transform: translateX(250%); }
        }
      `}</style>
    </div>
  );
};
