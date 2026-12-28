import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

import { mobileApi, type StudentSchoolMembership, type VerifiedSchool } from "../api/client";
import { useTheme } from "../theme/ThemeContext";
import type { ThemeColors } from "../theme/colors";

interface Props {
  accessToken: string;
  onBack: () => void;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function StudentSchoolMembershipScreen({ accessToken, onBack }: Props) {
  const { colors } = useTheme();
  const styles = createStyles(colors);
  const [schools, setSchools] = useState<VerifiedSchool[]>([]);
  const [memberships, setMemberships] = useState<StudentSchoolMembership[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [schoolResult, membershipResult] = await Promise.all([
        mobileApi.listVerifiedSchools(accessToken, undefined, 100),
        mobileApi.listStudentSchoolMemberships(accessToken),
      ]);
      setSchools(schoolResult.items);
      setMemberships(membershipResult.items);
    } catch (error) {
      Alert.alert("Unable to load schools", errorMessage(error, "Please try again."));
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const membershipBySchool = useMemo(
    () => new Map(memberships.map((membership) => [membership.school_id, membership])),
    [memberships],
  );
  const filteredSchools = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return schools;
    return schools.filter(
      (school) =>
        school.name.toLowerCase().includes(query) ||
        school.country.toLowerCase().includes(query) ||
        (school.address ?? "").toLowerCase().includes(query),
    );
  }, [schools, search]);

  const requestMembership = async (school: VerifiedSchool) => {
    setBusyId(school.id);
    try {
      await mobileApi.requestStudentSchoolMembership(accessToken, school.id);
      Alert.alert("Request sent", `Your request to join ${school.name} is awaiting review.`);
      await refresh();
    } catch (error) {
      Alert.alert("Request not sent", errorMessage(error, "Please try again."));
    } finally {
      setBusyId(null);
    }
  };

  const withdrawMembership = async (membership: StudentSchoolMembership) => {
    setBusyId(membership.id);
    try {
      await mobileApi.withdrawStudentSchoolMembership(accessToken, membership.id);
      Alert.alert("Request withdrawn", "Your pending school membership request was withdrawn.");
      await refresh();
    } catch (error) {
      Alert.alert("Unable to withdraw", errorMessage(error, "Please try again."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <View style={styles.root}>
      <Pressable onPress={onBack} style={styles.backBar}>
        <Text style={styles.backText}>‹ Back to More</Text>
      </Pressable>
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <Text style={styles.eyebrow}>SCHOOL COMMUNITY</Text>
        <Text style={styles.title}>My School</Text>
        <Text style={styles.description}>
          Request to join your verified school. An administrator reviews the request before you
          appear in its student roster.
        </Text>

        <View style={styles.notice}>
          <Text style={styles.noticeText}>
            School membership does not give teachers access to your learning activity. A teacher
            still needs your separate acceptance.
          </Text>
        </View>

        <Text style={styles.sectionTitle}>Your memberships</Text>
        {memberships.length === 0 ? (
          <Text style={styles.muted}>You have not requested membership in a school.</Text>
        ) : (
          memberships.map((membership) => (
            <View key={membership.id} style={styles.card}>
              <View style={styles.row}>
                <View style={styles.flex}>
                  <Text style={styles.cardTitle}>{membership.school_name}</Text>
                  <Text style={styles.muted}>{membership.country}</Text>
                </View>
                <Text style={[styles.status, statusColor(colors, membership.status)]}>
                  {membership.status}
                </Text>
              </View>
              {membership.review_note ? (
                <Text style={styles.muted}>Review note: {membership.review_note}</Text>
              ) : null}
              {membership.status === "pending" ? (
                <Pressable
                  style={styles.secondaryButton}
                  disabled={busyId === membership.id}
                  onPress={() => void withdrawMembership(membership)}
                >
                  <Text style={styles.secondaryButtonText}>
                    {busyId === membership.id ? "Saving…" : "Withdraw request"}
                  </Text>
                </Pressable>
              ) : null}
            </View>
          ))
        )}

        <Text style={styles.sectionTitle}>Verified schools</Text>
        <TextInput
          value={search}
          onChangeText={setSearch}
          placeholder="Search schools"
          placeholderTextColor={colors.textMuted}
          style={styles.input}
        />
        {loading ? (
          <ActivityIndicator color={colors.primary} />
        ) : filteredSchools.length === 0 ? (
          <Text style={styles.muted}>No verified schools match your search.</Text>
        ) : (
          filteredSchools.map((school) => {
            const membership = membershipBySchool.get(school.id);
            const blocked = membership?.status === "pending" || membership?.status === "active";
            return (
              <View key={school.id} style={styles.card}>
                <View style={styles.row}>
                  <View style={styles.flex}>
                    <Text style={styles.cardTitle}>{school.name}</Text>
                    <Text style={styles.muted}>
                      {[school.address, school.country].filter(Boolean).join(" · ")}
                    </Text>
                  </View>
                  <Text style={styles.verified}>Verified</Text>
                </View>
                <Pressable
                  style={[styles.primaryButton, blocked && styles.disabledButton]}
                  disabled={blocked || busyId === school.id}
                  onPress={() => void requestMembership(school)}
                >
                  <Text style={styles.primaryButtonText}>
                    {busyId === school.id
                      ? "Sending…"
                      : membership?.status === "active"
                        ? "Member"
                        : membership?.status === "pending"
                          ? "Awaiting review"
                          : membership
                            ? "Request again"
                            : "Request membership"}
                  </Text>
                </Pressable>
              </View>
            );
          })
        )}
      </ScrollView>
    </View>
  );
}

function statusColor(colors: ThemeColors, status: StudentSchoolMembership["status"]) {
  if (status === "active") return { color: colors.success };
  if (status === "pending") return { color: colors.warning };
  return { color: colors.danger };
}

function createStyles(colors: ThemeColors) {
  return StyleSheet.create({
    root: { flex: 1, backgroundColor: colors.bg },
    backBar: { paddingHorizontal: 18, paddingVertical: 12 },
    backText: { color: colors.primary, fontSize: 14, fontWeight: "700" },
    content: { padding: 18, gap: 12, paddingBottom: 36 },
    eyebrow: { color: colors.primary, fontSize: 11, fontWeight: "800", letterSpacing: 1.2 },
    title: { color: colors.text, fontSize: 26, fontWeight: "800" },
    description: { color: colors.textMuted, fontSize: 13, lineHeight: 19 },
    notice: { backgroundColor: colors.surface, borderRadius: 12, padding: 12 },
    noticeText: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
    sectionTitle: { color: colors.text, fontSize: 16, fontWeight: "800", marginTop: 10 },
    card: {
      backgroundColor: colors.surface,
      borderColor: colors.border,
      borderWidth: 1,
      borderRadius: 14,
      padding: 14,
      gap: 10,
    },
    row: {
      flexDirection: "row",
      alignItems: "flex-start",
      justifyContent: "space-between",
      gap: 12,
    },
    flex: { flex: 1 },
    cardTitle: { color: colors.text, fontSize: 14, fontWeight: "700" },
    muted: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
    status: { fontSize: 11, fontWeight: "800", textTransform: "capitalize" },
    verified: { color: colors.success, fontSize: 11, fontWeight: "800" },
    input: {
      borderColor: colors.border,
      borderWidth: 1,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      color: colors.text,
      backgroundColor: colors.surface,
    },
    primaryButton: {
      alignItems: "center",
      backgroundColor: colors.primary,
      borderRadius: 10,
      paddingVertical: 11,
    },
    primaryButtonText: { color: colors.bg, fontSize: 12, fontWeight: "800" },
    secondaryButton: {
      alignSelf: "flex-start",
      borderColor: colors.border,
      borderWidth: 1,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 8,
    },
    secondaryButtonText: { color: colors.text, fontSize: 12, fontWeight: "700" },
    disabledButton: { opacity: 0.55 },
  });
}
