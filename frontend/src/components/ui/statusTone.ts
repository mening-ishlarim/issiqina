export type Tone = 'neutral' | 'brand' | 'success' | 'warning' | 'danger';

export function getStatusTone(statusValue: string): Tone {
  switch (statusValue) {
    case 'delivered':
    case 'paid':
    case 'open':
      return 'success';
    case 'awaiting_payment':
    case 'pending':
    case 'reserved':
      return 'warning';
    case 'confirmed':
    case 'preparing':
    case 'on_the_way':
    case 'picked_up':
      return 'brand';
    case 'cancelled':
    case 'rejected':
    case 'refunded':
      return 'danger';
    default:
      return 'neutral';
  }
}
