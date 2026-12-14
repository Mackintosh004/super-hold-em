import React from 'react';
import './PotBadge.css';

export type PotBadgeProps = {
  /** 表示するポット額（未指定なら 0） */
  amount?: number;
  /** 追加クラス（親の .pot-badge を使う前提なので任意） */
  className?: string;
  /** 表示前置き（"POT "→任意に変更可能） */
  prefix?: string;
};

/** Pot 表示用の軽量バッジ（テキストのみ） */
export const PotBadge: React.FC<PotBadgeProps> = ({
  amount = 0,
  className,
  prefix = 'POT ',
}) => {
  return <div className={className}>{prefix}{amount}</div>;
};
