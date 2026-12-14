import React from 'react';
import type { Suit } from '../../types/game';
// src/components/table/PlayingCardImage.tsx
import './PlayingCardImage.css';

const suitName: Record<Suit, 'spade' | 'heart' | 'diamond' | 'club'> = {
  '♠': 'spade',
  '♥': 'heart',
  '♦': 'diamond',
  '♣': 'club',
};

type Props = {
  rank?: string;
  suit?: Suit;
  back?: boolean;
  className?: string;
  alt?: string;
};

export const PlayingCardImage: React.FC<Props> = ({ rank, suit, back, className, alt }) => {
  const src = back ? `/cards/back_navy_nomark.png` : `/cards/${rank}_${suitName[suit as Suit]}.png`;
  const a = back ? 'Card back' : (alt ?? `${rank ?? ''}${suit ?? ''}`);
  return <img className={`card-img ${className ?? ''}`} src={src} alt={a} draggable={false} />;
};
