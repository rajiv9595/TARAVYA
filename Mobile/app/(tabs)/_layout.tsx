import { Ionicons } from "@expo/vector-icons";
import { BlurTargetView } from "expo-blur";
import { Tabs } from "expo-router";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ComponentRef,
  type ReactNode,
  type RefObject,
} from "react";
import { StyleSheet, View } from "react-native";
import {
  FloatingGlassTabBar,
  type FloatingTabBarProps,
} from "@/components/layout/FloatingGlassTabBar";
import { PersistentTabHeader } from "@/components/layout/PersistentTabHeader";
import { ProfileSwitcherModal } from "@/components/vault/ProfileSwitcherModal";
import { ARCHIVAL_COLORS } from "@/theme/archival";

type BlurTargetInstance = ComponentRef<typeof View>;
type BlurTargetRef = RefObject<BlurTargetInstance | null>;

function BlurScreenContainer({
  routeKey,
  onRegister,
  children,
}: {
  routeKey: string;
  onRegister: (key: string, targetRef: BlurTargetRef | null) => void;
  children: ReactNode;
}) {
  const localRef = useRef<BlurTargetInstance | null>(null);

  useEffect(() => {
    onRegister(routeKey, localRef);
    return () => {
      onRegister(routeKey, null);
    };
  }, [routeKey, onRegister]);

  return (
    <BlurTargetView ref={localRef} style={styles.root}>
      {children}
    </BlurTargetView>
  );
}

function GlassTabBarWithTarget({
  refsByKey,
  ...props
}: FloatingTabBarProps & {
  refsByKey: Record<string, BlurTargetRef>;
}) {
  const activeRouteKey = props.state.routes[props.state.index]?.key;
  const blurTarget = activeRouteKey ? refsByKey[activeRouteKey] : undefined;

  return <FloatingGlassTabBar {...props} blurTarget={blurTarget} />;
}

export default function TabsLayout() {
  const [refsByKey, setRefsByKey] = useState<Record<string, BlurTargetRef>>({});

  const registerTargetRef = useCallback(
    (routeKey: string, targetRef: BlurTargetRef | null) => {
      setRefsByKey((prev) => {
        if (targetRef === null) {
          if (!(routeKey in prev)) {
            return prev;
          }
          const next = { ...prev };
          delete next[routeKey];
          return next;
        }
        if (prev[routeKey] === targetRef) {
          return prev;
        }
        return { ...prev, [routeKey]: targetRef };
      });
    },
    [],
  );

  return (
    <View style={styles.root}>
      <PersistentTabHeader />

      <Tabs
        screenLayout={({ route, children }) => (
          <BlurScreenContainer routeKey={route.key} onRegister={registerTargetRef}>
            {children}
          </BlurScreenContainer>
        )}
        tabBar={(props) => (
          <GlassTabBarWithTarget {...props} refsByKey={refsByKey} />
        )}
        screenOptions={{
          headerShown: false,
          sceneStyle: { backgroundColor: ARCHIVAL_COLORS.parchment },
        }}
      >
        <Tabs.Screen
          name="index"
          options={{
            title: "Today",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "sunny" : "sunny-outline"}
                size={19}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
        <Tabs.Screen
          name="charts"
          options={{
            title: "Charts",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "compass" : "compass-outline"}
                size={19}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
        <Tabs.Screen
          name="ai"
          options={{
            title: "AI Council",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "sparkles" : "sparkles-outline"}
                size={19}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
        <Tabs.Screen
          name="tools"
          options={{
            title: "Horary",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "grid" : "grid-outline"}
                size={19}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
        <Tabs.Screen
          name="vault"
          options={{
            title: "Vault",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "book" : "book-outline"}
                size={19}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
      </Tabs>

      <ProfileSwitcherModal />
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: ARCHIVAL_COLORS.parchment,
  },
});
