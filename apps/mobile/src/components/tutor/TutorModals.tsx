import React, { useMemo } from "react";
import {
  FlatList,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { Feather, Ionicons } from "@expo/vector-icons";
import { ThreadSummary } from "../../api/client";
import { ThemeColors } from "../../theme/colors";
import { useTheme } from "../../theme/ThemeContext";

interface TutorModalsProps {
  threadsModalOpen: boolean;
  onCloseThreadsModal: () => void;
  threadSearch: string;
  onChangeThreadSearch: (value: string) => void;
  filteredThreads: ThreadSummary[];
  threadsCount: number;
  threadsTotal: number;
  loadingMoreThreads: boolean;
  onLoadMoreThreads: () => void;
  activeThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onDeleteThread: (threadId: string) => void;
  onNewSession?: () => void;
  onOpenRename?: () => void;
  onShareThread?: () => void;
  onOpenEscalate?: () => void;

  renameOpen: boolean;
  onCloseRename: () => void;
  renameTitle: string;
  onChangeRenameTitle: (value: string) => void;
  renameSubject: string;
  onChangeRenameSubject: (value: string) => void;
  onSaveRename: () => void;

  editingMessageId: string | null;
  onCloseEditingMessage: () => void;
  editingText: string;
  onChangeEditingText: (value: string) => void;
  onSaveEditedMessage: () => void;

  escalateOpen: boolean;
  onCloseEscalate: () => void;
  teacherEmail: string;
  onChangeTeacherEmail: (value: string) => void;
  escalateReason: string;
  onChangeEscalateReason: (value: string) => void;
  escalating: boolean;
  onSubmitEscalate: () => void;
}

export function TutorModals(props: TutorModalsProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  return (
    <>
      {/* Threads Slide-Over Sidebar Drawer */}
      <Modal
        visible={props.threadsModalOpen}
        transparent
        animationType="fade"
        onRequestClose={props.onCloseThreadsModal}
      >
        <View style={styles.drawerBackdrop}>
          <KeyboardAvoidingView behavior="padding" style={styles.drawerPanel}>
            <View style={styles.drawerTopBar}>
              <Text style={styles.modalTitle} numberOfLines={1}>
                Conversations
              </Text>
              <View style={styles.drawerTopActions}>
                {props.onNewSession ? (
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="New chat"
                    onPress={() => {
                      props.onCloseThreadsModal();
                      props.onNewSession?.();
                    }}
                    style={styles.drawerIconBtn}
                  >
                    <Feather name="edit" size={18} color={colors.primary} />
                  </Pressable>
                ) : null}
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Close conversations"
                  onPress={props.onCloseThreadsModal}
                  style={styles.drawerIconBtn}
                >
                  <Ionicons name="close" size={22} color={colors.text} />
                </Pressable>
              </View>
            </View>

            {/* Quick actions moved from Tutor header into the top of the drawer */}
            <View style={styles.drawerQuickActions}>
              {props.onOpenRename ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Rename conversation"
                  onPress={() => {
                    props.onCloseThreadsModal();
                    props.onOpenRename?.();
                  }}
                  style={styles.drawerActionChip}
                >
                  <Feather name="edit-2" size={14} color={colors.textSecondary} />
                  <Text style={styles.drawerActionText}>Edit</Text>
                </Pressable>
              ) : null}
              {props.onShareThread ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Share conversation"
                  onPress={() => {
                    props.onCloseThreadsModal();
                    props.onShareThread?.();
                  }}
                  style={styles.drawerActionChip}
                >
                  <Feather name="share" size={14} color={colors.textSecondary} />
                  <Text style={styles.drawerActionText}>Share</Text>
                </Pressable>
              ) : null}
              {props.onOpenEscalate ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Ask a teacher"
                  onPress={() => {
                    props.onCloseThreadsModal();
                    props.onOpenEscalate?.();
                  }}
                  style={[styles.drawerActionChip, styles.drawerActionChipPrimary]}
                >
                  <Ionicons name="school-outline" size={14} color={colors.primary} />
                  <Text style={[styles.drawerActionText, { color: colors.primary }]}>Teacher</Text>
                </Pressable>
              ) : null}
            </View>

            <TextInput
              accessibilityLabel="Search conversations"
              value={props.threadSearch}
              onChangeText={props.onChangeThreadSearch}
              placeholder="Search conversations..."
              placeholderTextColor={colors.textMuted}
              style={styles.searchInput}
            />
            <FlatList
              data={props.filteredThreads}
              keyExtractor={(t) => t.id}
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={{ gap: 8, paddingVertical: 12 }}
              ListFooterComponent={
                props.threadsCount < props.threadsTotal ? (
                  <Pressable
                    onPress={props.onLoadMoreThreads}
                    disabled={props.loadingMoreThreads}
                    style={styles.loadOlderBtn}
                  >
                    <Text style={styles.loadOlderText}>
                      {props.loadingMoreThreads
                        ? "Loading…"
                        : `Load more (${props.threadsTotal - props.threadsCount})`}
                    </Text>
                  </Pressable>
                ) : undefined
              }
              renderItem={({ item }) => (
                <View style={styles.threadRow}>
                  <Pressable
                    onPress={() => {
                      props.onSelectThread(item.id);
                      props.onCloseThreadsModal();
                    }}
                    style={[
                      styles.threadSelect,
                      item.id === props.activeThreadId && styles.threadSelectActive,
                    ]}
                  >
                    <Text
                      style={[
                        styles.threadSelectText,
                        item.id === props.activeThreadId && { color: colors.primary },
                      ]}
                      numberOfLines={1}
                    >
                      {item.title || "New Study Session"}
                    </Text>
                  </Pressable>
                  <Pressable
                    onPress={() => props.onDeleteThread(item.id)}
                    style={styles.deleteThreadBtn}
                  >
                    <Ionicons name="trash-outline" size={16} color={colors.danger} />
                  </Pressable>
                </View>
              )}
            />
          </KeyboardAvoidingView>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Dismiss conversations drawer"
            style={styles.drawerScrim}
            onPress={props.onCloseThreadsModal}
          />
        </View>
      </Modal>

      {/* Rename / Subject Modal */}
      <Modal
        visible={props.renameOpen}
        transparent
        animationType="fade"
        onRequestClose={props.onCloseRename}
      >
        <KeyboardAvoidingView behavior="padding" style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Edit Conversation</Text>
            <TextInput
              value={props.renameTitle}
              onChangeText={props.onChangeRenameTitle}
              placeholder="Session title"
              placeholderTextColor={colors.textMuted}
              style={styles.dialogInput}
            />
            <TextInput
              value={props.renameSubject}
              onChangeText={props.onChangeRenameSubject}
              placeholder="Subject (e.g. Chemistry)"
              placeholderTextColor={colors.textMuted}
              style={styles.dialogInput}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={props.onCloseRename} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable onPress={props.onSaveRename} style={styles.submitBtn}>
                <Text style={styles.submitBtnText}>Save</Text>
              </Pressable>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>

      {/* Edit User Message Modal */}
      <Modal
        visible={Boolean(props.editingMessageId)}
        transparent
        animationType="fade"
        onRequestClose={props.onCloseEditingMessage}
      >
        <KeyboardAvoidingView behavior="padding" style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Edit & Resend</Text>
            <TextInput
              value={props.editingText}
              onChangeText={props.onChangeEditingText}
              multiline
              style={[styles.dialogInput, { minHeight: 80 }]}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={props.onCloseEditingMessage} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable onPress={props.onSaveEditedMessage} style={styles.submitBtn}>
                <Text style={styles.submitBtnText}>Resend</Text>
              </Pressable>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>

      {/* Teacher Review Modal */}
      <Modal
        visible={props.escalateOpen}
        transparent
        animationType="fade"
        onRequestClose={props.onCloseEscalate}
      >
        <KeyboardAvoidingView behavior="padding" style={styles.overlay}>
          <View style={styles.dialog}>
            <Text style={styles.dialogTitle}>Request Teacher Review</Text>
            <TextInput
              value={props.teacherEmail}
              onChangeText={props.onChangeTeacherEmail}
              placeholder="Teacher email (optional)"
              placeholderTextColor={colors.textMuted}
              autoCapitalize="none"
              style={styles.dialogInput}
            />
            <TextInput
              value={props.escalateReason}
              onChangeText={props.onChangeEscalateReason}
              placeholder="What would you like verified?"
              placeholderTextColor={colors.textMuted}
              multiline
              style={[styles.dialogInput, { minHeight: 80 }]}
            />
            <View style={styles.dialogActions}>
              <Pressable onPress={props.onCloseEscalate} style={styles.cancelBtn}>
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </Pressable>
              <Pressable
                onPress={props.onSubmitEscalate}
                disabled={props.escalating}
                style={styles.submitBtn}
              >
                <Text style={styles.submitBtnText}>{props.escalating ? "Sending…" : "Submit"}</Text>
              </Pressable>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    drawerBackdrop: {
      flex: 1,
      flexDirection: "row",
      alignItems: "center",
      paddingLeft: 10,
      paddingVertical: Platform.OS === "ios" ? 48 : 36,
      backgroundColor: "rgba(0,0,0,0.45)",
    },
    drawerPanel: {
      width: "82%",
      maxWidth: 320,
      maxHeight: "88%",
      minHeight: 360,
      backgroundColor: colors.bg,
      paddingHorizontal: 14,
      paddingTop: 16,
      paddingBottom: 16,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 20,
      shadowColor: "#000",
      shadowOpacity: 0.22,
      shadowRadius: 14,
      shadowOffset: { width: 0, height: 6 },
      elevation: 10,
      gap: 10,
    },
    drawerScrim: {
      flex: 1,
    },
    drawerTopBar: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "space-between",
      gap: 8,
    },
    drawerTopActions: {
      flexDirection: "row",
      alignItems: "center",
      gap: 4,
    },
    drawerIconBtn: {
      width: 34,
      height: 34,
      borderRadius: 9,
      alignItems: "center",
      justifyContent: "center",
    },
    drawerQuickActions: {
      flexDirection: "row",
      alignItems: "center",
      gap: 6,
      paddingBottom: 4,
      borderBottomWidth: StyleSheet.hairlineWidth,
      borderBottomColor: colors.border,
    },
    drawerActionChip: {
      flex: 1,
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "center",
      gap: 5,
      paddingVertical: 8,
      paddingHorizontal: 8,
      borderRadius: 10,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
    },
    drawerActionChipPrimary: {
      backgroundColor: colors.primarySoft,
      borderColor: "rgba(212, 117, 74, 0.35)",
    },
    drawerActionText: {
      fontSize: 12.5,
      fontWeight: "600",
      color: colors.text,
    },
    modalContainer: {
      flex: 1,
      backgroundColor: colors.bg,
      padding: 16,
      paddingTop: 50,
    },
    modalHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      marginBottom: 12,
    },
    modalTitle: { fontSize: 18, fontWeight: "800", color: colors.text },
    searchInput: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 12,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 14,
      color: colors.text,
    },
    loadOlderBtn: {
      alignSelf: "center",
      paddingHorizontal: 14,
      paddingVertical: 8,
      borderRadius: 999,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      marginBottom: 6,
    },
    loadOlderText: { fontSize: 12, fontWeight: "600", color: colors.primary },
    threadRow: { flexDirection: "row", alignItems: "center", gap: 8 },
    threadSelect: {
      flex: 1,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 12,
      paddingHorizontal: 14,
      paddingVertical: 12,
    },
    threadSelectActive: {
      borderColor: colors.primary,
      backgroundColor: colors.primarySoft,
    },
    threadSelectText: { fontSize: 14, fontWeight: "600", color: colors.text },
    deleteThreadBtn: { padding: 10 },
    overlay: {
      flex: 1,
      backgroundColor: "rgba(0,0,0,0.45)",
      justifyContent: "center",
      padding: 20,
    },
    dialog: {
      backgroundColor: colors.surface,
      borderRadius: 16,
      padding: 18,
      gap: 10,
    },
    dialogTitle: { fontSize: 16, fontWeight: "700", color: colors.text },
    dialogInput: {
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.bg,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      fontSize: 15,
      color: colors.text,
    },
    dialogActions: {
      flexDirection: "row",
      justifyContent: "flex-end",
      gap: 10,
      marginTop: 6,
    },
    cancelBtn: { paddingHorizontal: 14, paddingVertical: 10 },
    cancelBtnText: {
      fontSize: 14,
      fontWeight: "600",
      color: colors.textMuted,
    },
    submitBtn: {
      backgroundColor: colors.primary,
      borderRadius: 10,
      paddingHorizontal: 16,
      paddingVertical: 10,
    },
    submitBtnText: { fontSize: 14, fontWeight: "700", color: colors.white },
  });
