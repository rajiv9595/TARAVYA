import { BlurView } from "expo-blur";
import { GlassView, isLiquidGlassAvailable } from "expo-glass-effect";
import type { Tabs } from "expo-router";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentProps,
  type ComponentRef,
  type RefObject,
} from "react";
import {
  Animated,
  PanResponder,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type LayoutChangeEvent,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
} from "@/theme/archival";

export type FloatingTabBarProps = Parameters<
  NonNullable<ComponentProps<typeof Tabs>["tabBar"]>
>[0] & {
  blurTarget?: RefObject<ComponentRef<typeof View> | null>;
};

export const FLOATING_TAB_BAR_CLEARANCE = 88;

const ROW_PADDING_H = 6;
const ROW_PADDING_V = 6;
const TAB_GAP = 2;

export function FloatingGlassTabBar({
  state,
  descriptors,
  emitter,
  navigateToTab,
  insets: tabInsets,
  blurTarget,
}: FloatingTabBarProps) {
  const safeInsets = useSafeAreaInsets();
  const bottomOffset = Math.max(tabInsets?.bottom ?? 0, safeInsets.bottom, 12) + 8;
  const useLiquidGlass = Platform.OS === "ios" && isLiquidGlassAvailable();

  const routeCount = Math.max(state.routes.length, 1);
  const [rowWidth, setRowWidth] = useState(0);
  const [dragHoverIndex, setDragHoverIndex] = useState<number | null>(null);

  const slotWidth = useMemo(() => {
    if (rowWidth <= ROW_PADDING_H * 2) {
      return 0;
    }
    const usable = rowWidth - ROW_PADDING_H * 2 - TAB_GAP * (routeCount - 1);
    return Math.max(0, usable / routeCount);
  }, [rowWidth, routeCount]);

  const stepWidth = slotWidth > 0 ? slotWidth + TAB_GAP : 0;

  // Use useState-initialized Animated.Values so JSX style props never read .current during render.
  const [translateX] = useState(() => new Animated.Value(0));
  const [jellyScaleX] = useState(() => new Animated.Value(1));
  const [jellyScaleY] = useState(() => new Animated.Value(1));

  const prevIndexRef = useRef(state.index);
  const hasMeasuredRef = useRef(false);

  const triggerJellySettle = useCallback(
    (targetIdx: number, currentStep: number, stretchPeak = 1.24, squashDepth = 0.9) => {
      if (currentStep <= 0) {
        return;
      }

      Animated.parallel([
        Animated.spring(translateX, {
          toValue: targetIdx * currentStep,
          stiffness: 200,
          damping: 15,
          mass: 0.9,
          useNativeDriver: true,
        }),
        Animated.sequence([
          Animated.parallel([
            Animated.timing(jellyScaleX, {
              toValue: stretchPeak,
              duration: 95,
              useNativeDriver: true,
            }),
            Animated.timing(jellyScaleY, {
              toValue: squashDepth,
              duration: 95,
              useNativeDriver: true,
            }),
          ]),
          Animated.parallel([
            Animated.spring(jellyScaleX, {
              toValue: 1,
              stiffness: 240,
              damping: 8,
              mass: 0.75,
              useNativeDriver: true,
            }),
            Animated.spring(jellyScaleY, {
              toValue: 1,
              stiffness: 240,
              damping: 8,
              mass: 0.75,
              useNativeDriver: true,
            }),
          ]),
        ]),
      ]).start();
    },
    [translateX, jellyScaleX, jellyScaleY],
  );

  useEffect(() => {
    if (stepWidth <= 0) {
      return;
    }

    if (!hasMeasuredRef.current) {
      hasMeasuredRef.current = true;
      prevIndexRef.current = state.index;
      translateX.setValue(state.index * stepWidth);
      return;
    }

    if (prevIndexRef.current !== state.index) {
      const distance = Math.abs(state.index - prevIndexRef.current);
      prevIndexRef.current = state.index;
      const peak = Math.min(1.38, 1.18 + distance * 0.06);
      const squash = Math.max(0.84, 0.93 - distance * 0.02);
      triggerJellySettle(state.index, stepWidth, peak, squash);
    } else {
      translateX.setValue(state.index * stepWidth);
    }
  }, [state.index, stepWidth, translateX, triggerJellySettle]);

  const activeIndex = state.index;
  const routes = state.routes;

  const panResponder = useMemo(() => {
    const dragStartOffset = activeIndex * stepWidth;

    return PanResponder.create({
      onStartShouldSetPanResponder: () => false,
      onMoveShouldSetPanResponder: (_, gs) =>
        stepWidth > 0 && Math.abs(gs.dx) > 8 && Math.abs(gs.dx) > Math.abs(gs.dy),
      onPanResponderGrant: () => {
        setDragHoverIndex(activeIndex);
        Animated.parallel([
          Animated.timing(jellyScaleX, {
            toValue: 1.16,
            duration: 90,
            useNativeDriver: true,
          }),
          Animated.timing(jellyScaleY, {
            toValue: 0.92,
            duration: 90,
            useNativeDriver: true,
          }),
        ]).start();
      },
      onPanResponderMove: (_, gs) => {
        const count = routes.length;
        if (stepWidth <= 0 || count <= 1) {
          return;
        }
        const maxOffset = (count - 1) * stepWidth;
        const clamped = Math.max(0, Math.min(maxOffset, dragStartOffset + gs.dx));
        translateX.setValue(clamped);

        const speedBoost = Math.min(0.14, Math.abs(gs.vx) * 0.05);
        jellyScaleX.setValue(1.14 + speedBoost);
        jellyScaleY.setValue(0.93 - speedBoost * 0.4);

        const hovered = Math.max(0, Math.min(count - 1, Math.round(clamped / stepWidth)));
        setDragHoverIndex(hovered);
      },
      onPanResponderRelease: (_, gs) => {
        const count = routes.length;
        setDragHoverIndex(null);
        if (stepWidth <= 0 || count <= 0) {
          return;
        }
        const maxOffset = Math.max(0, (count - 1) * stepWidth);
        const projected = Math.max(
          0,
          Math.min(maxOffset, dragStartOffset + gs.dx + gs.vx * 28),
        );
        const targetIdx = Math.max(
          0,
          Math.min(count - 1, Math.round(projected / stepWidth)),
        );
        triggerJellySettle(targetIdx, stepWidth, 1.2, 0.91);

        const targetRoute = routes[targetIdx];
        if (!targetRoute) {
          return;
        }
        const event = emitter.emit({
          type: "tabPress",
          target: targetRoute.key,
          canPreventDefault: true,
        });
        if (targetIdx !== activeIndex && !event.defaultPrevented) {
          navigateToTab(targetRoute.key);
        }
      },
      onPanResponderTerminate: () => {
        setDragHoverIndex(null);
        triggerJellySettle(activeIndex, stepWidth, 1.12, 0.94);
      },
    });
  }, [
    stepWidth,
    activeIndex,
    routes,
    emitter,
    navigateToTab,
    translateX,
    jellyScaleX,
    jellyScaleY,
    triggerJellySettle,
  ]);

  const handleRowLayout = (event: LayoutChangeEvent) => {
    const nextWidth = event.nativeEvent.layout.width;
    if (Math.abs(nextWidth - rowWidth) > 0.5) {
      setRowWidth(nextWidth);
    }
  };

  return (
    <View
      pointerEvents="box-none"
      style={[styles.outerContainer, { bottom: bottomOffset }]}
    >
      <View style={styles.pillShell}>
        {useLiquidGlass ? (
          <GlassView
            style={StyleSheet.absoluteFill}
            glassEffectStyle="regular"
            tintColor="rgba(250, 247, 240, 0.42)"
            colorScheme="light"
            isInteractive
          />
        ) : (
          <>
            <BlurView
              blurTarget={blurTarget}
              blurMethod="dimezisBlurView"
              intensity={88}
              blurReductionFactor={2}
              tint={Platform.OS === "ios" ? "systemMaterialLight" : "light"}
              style={StyleSheet.absoluteFill}
            />
            <View pointerEvents="none" style={styles.archivalGlassTint} />
          </>
        )}

        <View pointerEvents="none" style={styles.innerGlassRim} />

        <View
          style={styles.row}
          onLayout={handleRowLayout}
          {...panResponder.panHandlers}
        >
          {slotWidth > 0 ? (
            <Animated.View
              pointerEvents="none"
              style={[
                styles.jellyIndicator,
                {
                  width: slotWidth,
                  transform: [
                    { translateX },
                    { scaleX: jellyScaleX },
                    { scaleY: jellyScaleY },
                  ],
                },
              ]}
            >
              <View style={styles.jellyTopGleam} />
            </Animated.View>
          ) : null}

          {state.routes.map((route, index) => {
            const { options } = descriptors[route.key];
            const isSelected = (dragHoverIndex ?? state.index) === index;

            const rawLabel =
              typeof options.tabBarLabel === "string"
                ? options.tabBarLabel
                : options.title ?? route.name;

            const color = isSelected
              ? ARCHIVAL_COLORS.crimson
              : ARCHIVAL_COLORS.inkMuted;

            const onPress = () => {
              const event = emitter.emit({
                type: "tabPress",
                target: route.key,
                canPreventDefault: true,
              });
              if (index !== state.index && !event.defaultPrevented) {
                navigateToTab(route.key);
              }
            };

            const onLongPress = () => {
              emitter.emit({
                type: "tabLongPress",
                target: route.key,
              });
            };

            return (
              <Pressable
                key={route.key}
                accessibilityRole="tab"
                accessibilityState={state.index === index ? { selected: true } : {}}
                accessibilityLabel={options.tabBarAccessibilityLabel ?? rawLabel}
                testID={options.tabBarButtonTestID}
                onPress={onPress}
                onLongPress={onLongPress}
                style={({ pressed }) => [
                  styles.tabButton,
                  pressed && !isSelected && styles.tabButtonPressed,
                ]}
              >
                {options.tabBarIcon
                  ? options.tabBarIcon({
                      focused: isSelected,
                      color,
                      size: 20,
                    })
                  : null}
                <Text
                  numberOfLines={1}
                  style={[
                    styles.tabLabel,
                    { color },
                    isSelected && styles.tabLabelActive,
                  ]}
                >
                  {rawLabel}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  outerContainer: {
    position: "absolute",
    left: 14,
    right: 14,
    alignItems: "center",
    zIndex: 50,
  },
  pillShell: {
    width: "100%",
    borderRadius: 999,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "rgba(216, 207, 192, 0.92)",
    backgroundColor: "rgba(250, 247, 240, 0.14)",
    ...Platform.select({
      ios: {
        shadowColor: ARCHIVAL_COLORS.ink,
        shadowOffset: { width: 0, height: 8 },
        shadowOpacity: 0.1,
        shadowRadius: 16,
      },
      android: {
        elevation: 0,
      },
      default: {},
    }),
  },
  archivalGlassTint: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(250, 247, 240, 0.22)",
  },
  innerGlassRim: {
    ...StyleSheet.absoluteFill,
    borderRadius: 999,
    borderTopWidth: 1,
    borderLeftWidth: 1,
    borderRightWidth: 1,
    borderBottomWidth: 1,
    borderTopColor: "rgba(255, 255, 255, 0.82)",
    borderLeftColor: "rgba(255, 255, 255, 0.5)",
    borderRightColor: "rgba(255, 255, 255, 0.5)",
    borderBottomColor: "rgba(216, 207, 192, 0.55)",
  },
  row: {
    position: "relative",
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: ROW_PADDING_H,
    paddingVertical: ROW_PADDING_V,
    gap: TAB_GAP,
  },
  jellyIndicator: {
    position: "absolute",
    left: ROW_PADDING_H,
    top: ROW_PADDING_V,
    bottom: ROW_PADDING_V,
    borderRadius: 999,
    backgroundColor: "rgba(239, 232, 218, 0.62)",
    borderWidth: 1,
    borderColor: "rgba(124, 36, 29, 0.22)",
    overflow: "hidden",
    shadowColor: ARCHIVAL_COLORS.crimson,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.08,
    shadowRadius: 6,
  },
  jellyTopGleam: {
    height: "45%",
    width: "100%",
    backgroundColor: "rgba(255, 255, 255, 0.36)",
  },
  tabButton: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 6,
    paddingHorizontal: 2,
    borderRadius: 999,
    gap: 2,
    minHeight: 48,
    zIndex: 2,
  },
  tabButtonPressed: {
    opacity: 0.72,
  },
  tabLabel: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
    fontSize: 10.5,
    lineHeight: 13,
  },
  tabLabelActive: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
  },
});
