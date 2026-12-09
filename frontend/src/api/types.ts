import type { components } from './schema';

export type SupportedLang = 'uz' | 'ru' | 'en';

export type User = components['schemas']['User'];
export type Category = components['schemas']['Category'];
export type CategoryRequest = components['schemas']['CategoryRequest'];
export type Restaurant = components['schemas']['Restaurant'];
export type RestaurantRequest = components['schemas']['RestaurantRequest'];
export type ProductCategory = components['schemas']['ProductCategory'];
export type ProductCategoryRequest = components['schemas']['ProductCategoryRequest'];
export type Product = components['schemas']['Product'];
export type ProductRequest = components['schemas']['ProductRequest'];
export type OrderStatus = components['schemas']['OrderStatusEnum'];
export type PaymentStatus = components['schemas']['PaymentStatusEnum'];
export type Payment = components['schemas']['Payment'];
export type CardBrand = components['schemas']['CardBrandEnum'];
export type OrderItem = components['schemas']['OrderItem'];
export type OrderCreateRequest = components['schemas']['OrderCreateRequest'];
export type DemoPaymentRequest = components['schemas']['DemoPaymentRequest'];
export type Courier = components['schemas']['Courier'];
export type CourierRegisterRequest = components['schemas']['CourierRegisterRequest'];
export type CourierLocationRequest = components['schemas']['CourierLocationRequest'];
export type VehicleType = components['schemas']['VehicleTypeEnum'];
export type DeliveryStage = components['schemas']['StageEnum'];

export type PaginatedResponse<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export interface AssignedCourierSummary {
  assignment_id: number;
  courier_id: number;
  name: string;
  phone_number: string;
  vehicle_type: VehicleType;
  stage: DeliveryStage;
  distance_km: string | number | null;
  latitude: string | null;
  longitude: string | null;
}

export interface Order extends Omit<components['schemas']['Order'], 'assigned_courier'> {
  assigned_courier: AssignedCourierSummary | null;
}

export interface DeliveryDestination {
  phase: 'to_restaurant' | 'to_customer';
  label: string;
  name: string;
  address: string;
  phone_number: string;
  latitude: string | null;
  longitude: string | null;
  distance_km: number | null;
  yandex_maps_url: string | null;
  google_maps_url: string | null;
}

export interface DeliveryAssignment
  extends Omit<components['schemas']['DeliveryAssignment'], 'destination'> {
  destination: DeliveryDestination | null;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface AuthTokenResponse {
  detail: string;
  user: User;
  tokens: TokenPair;
}

export interface RegisterResponse {
  detail: string;
  email: string;
  verify_url: string;
}

export interface PasswordResetRequestResponse {
  detail: string;
  email: string;
  next_step_url: string;
}

export interface PasswordResetVerifyResponse {
  detail: string;
  email: string;
  reset_token: string;
  next_step_url: string;
}

export interface PayInfoResponse {
  order_id: number;
  restaurant_name: string;
  payment: Payment;
  rules: {
    visa_prefix: string;
    visa_requires_cvv: boolean;
    other_requires_cvv: boolean;
  };
}

export interface PayConfirmResponse {
  detail: string;
  payment: Payment;
  order: Order;
}

export interface CourierEmptyDeliveryResponse {
  detail: string;
  delivery: null;
}

export interface CourierRejectResponse {
  detail: string;
  reassigned: boolean;
}
