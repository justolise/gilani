import { useWindowDimensions } from "react-native";

export interface ResponsiveLayout {
  width: number;
  height: number;
  isCompact: boolean;
  isTablet: boolean;
  isLargeTablet: boolean;
  gridColumns: 2 | 3 | 4;
  maxContentWidth: number;
}

export function useResponsiveLayout(): ResponsiveLayout {
  const { width, height } = useWindowDimensions();
  const isCompact = width < 380;
  const isTablet = width >= 640;
  const isLargeTablet = width >= 960;
  const gridColumns: 2 | 3 | 4 = isLargeTablet ? 4 : isTablet ? 3 : 2;
  const maxContentWidth = isLargeTablet ? 960 : isTablet ? 720 : width;

  return {
    width,
    height,
    isCompact,
    isTablet,
    isLargeTablet,
    gridColumns,
    maxContentWidth,
  };
}
