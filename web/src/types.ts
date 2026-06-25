export type Pose = {
  x: number;
  y: number;
  theta: number;
  mapId: string;
  localized: boolean;
};

export type RobotSummary = {
  identity: string;
  manufacturer: string;
  serialNumber: string;
  type: string;
  color: string;
  orderId: string;
  lastNodeId: string;
  position: Pose;
  nodeStates: unknown[];
  edgeStates: unknown[];
  raw: unknown;
};

export type HotelZone = {
  x: number;
  y: number;
  width: number;
  height: number;
  label: string;
};

export type HotelMap = {
  mapId: string;
  width: number;
  height: number;
  zones: Record<string, HotelZone>;
};
