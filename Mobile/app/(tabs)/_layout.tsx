import { Ionicons } from "@expo/vector-icons";
import { Tabs } from "expo-router";
import { StyleSheet, View } from "react-native";
import { PersistentTabHeader } from "@/components/layout/PersistentTabHeader";
import { ProfileSwitcherModal } from "@/components/vault/ProfileSwitcherModal";
import { ARCHIVAL_COLORS, ARCHIVAL_FONT_FAMILIES } from "@/theme/archival";

export default function TabsLayout() {
  return (
    <View style={styles.root}>
      <PersistentTabHeader />

      <Tabs
        screenOptions={{
          headerShown: false,
          sceneStyle: { backgroundColor: ARCHIVAL_COLORS.parchment },
          tabBarStyle: {
            backgroundColor: ARCHIVAL_COLORS.surface,
            borderTopWidth: 1,
            borderTopColor: ARCHIVAL_COLORS.border,
            height: 62,
            paddingTop: 6,
            paddingBottom: 8,
            elevation: 0,
            shadowOpacity: 0,
          },
          tabBarActiveTintColor: ARCHIVAL_COLORS.crimson,
          tabBarInactiveTintColor: ARCHIVAL_COLORS.inkMuted,
          tabBarLabelStyle: {
            fontFamily: ARCHIVAL_FONT_FAMILIES.sansMedium,
            fontSize: 11,
            lineHeight: 14,
          },
        }}
      >
        <Tabs.Screen
          name="index"
          options={{
            title: "Today",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "sunny" : "sunny-outline"}
                size={20}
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
                size={20}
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
                size={20}
                color={focused ? ARCHIVAL_COLORS.crimson : ARCHIVAL_COLORS.inkMuted}
              />
            ),
          }}
        />
        <Tabs.Screen
          name="tools"
          options={{
            title: "Horary & Match",
            tabBarIcon: ({ focused }) => (
              <Ionicons
                name={focused ? "grid" : "grid-outline"}
                size={20}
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
                size={20}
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
