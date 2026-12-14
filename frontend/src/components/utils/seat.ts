// src/components/utils/seat.ts
import type { Seat } from '../../types/game';

export const toLocalSeat = (serverSeat: Seat, mySeat: Seat): Seat =>
  (mySeat === 'hero') ? serverSeat : (serverSeat === 'hero' ? 'villain' : 'hero');
