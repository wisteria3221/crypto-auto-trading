"use client";

/**
 * タスク 25.7: リスク管理ページ
 *
 * リスクルール編集フォームを表示するリスク管理ページ
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Shield,
} from "lucide-react";
import { riskApi } from "@/lib/api-client";
import type { RiskRule, RiskStatus, RiskAlert } from "@/types/api";

// ---------------------------------------------------------------------------
// リスクステータスアイコン
// ---------------------------------------------------------------------------

function RiskStatusIcon({ overall }: { overall: RiskStatus["overall"] }) {
  if (overall === "normal") {
    return <CheckCircle className="h-5 w-5 text-green-500" />;
  }
  if (overall === "warning") {
    return <AlertTriangle className="h-5 w-5 text-yellow-500" />;
  }
  return <XCircle className="h-5 w-5 text-red-500" />;
}

function RiskStatusBadge({ overall }: { overall: RiskStatus["overall"] }) {
  const config = {
    normal: { label: "正常", className: "bg-green-500 text-white" },
    warning: { label: "警告", className: "bg-yellow-500 text-white" },
    critical: { label: "危険", className: "bg-red-500 text-white" },
  };
  const { label, className } = config[overall] ?? {
    label: overall,
    className: "",
  };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// アクションバッジ
// ---------------------------------------------------------------------------

function ActionBadge({ action }: { action: RiskRule["action"] }) {
  const config = {
    warn: { label: "警告", className: "bg-yellow-100 text-yellow-800" },
    halt: { label: "停止", className: "bg-red-100 text-red-800" },
    reduce: { label: "縮小", className: "bg-orange-100 text-orange-800" },
  };
  const { label, className } = config[action] ?? {
    label: action,
    className: "",
  };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// アラート重要度バッジ
// ---------------------------------------------------------------------------

function SeverityBadge({ severity }: { severity: RiskAlert["severity"] }) {
  const config = {
    low: { label: "低", className: "bg-blue-100 text-blue-800" },
    medium: { label: "中", className: "bg-yellow-100 text-yellow-800" },
    high: { label: "高", className: "bg-orange-100 text-orange-800" },
    critical: { label: "危機", className: "bg-red-500 text-white" },
  };
  const { label, className } = config[severity] ?? {
    label: severity,
    className: "",
  };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// ルール編集ダイアログ
// ---------------------------------------------------------------------------

interface RuleEditDialogProps {
  rule: RiskRule | null;
  open: boolean;
  onClose: () => void;
}

function RuleEditDialog({ rule, open, onClose }: RuleEditDialogProps) {
  const queryClient = useQueryClient();
  const [threshold, setThreshold] = useState(rule?.threshold ?? 0);
  const [enabled, setEnabled] = useState(rule?.enabled ?? true);

  const updateRule = useMutation({
    mutationFn: ({ id, data }: { id: string; data: unknown }) =>
      riskApi.updateRule(id, data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["risk", "rules"] });
      onClose();
    },
  });

  const handleSave = async () => {
    if (!rule) return;
    await updateRule.mutateAsync({
      id: rule.id,
      data: { threshold, enabled },
    });
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>リスクルール編集: {rule?.name}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          {rule?.description && (
            <p className="text-sm text-muted-foreground">{rule.description}</p>
          )}

          <div className="space-y-1">
            <Label htmlFor="threshold">閾値</Label>
            <Input
              id="threshold"
              type="number"
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
              step={0.01}
            />
          </div>

          <div className="flex items-center gap-3">
            <Switch
              id="enabled"
              checked={enabled}
              onCheckedChange={setEnabled}
            />
            <Label htmlFor="enabled">
              {enabled ? "有効" : "無効"}
            </Label>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            キャンセル
          </Button>
          <Button onClick={handleSave} disabled={updateRule.isPending}>
            {updateRule.isPending ? "保存中..." : "保存"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function RiskPage() {
  const [selectedRule, setSelectedRule] = useState<RiskRule | null>(null);
  const [isRuleEditOpen, setIsRuleEditOpen] = useState(false);

  // リスクルール一覧の取得
  const {
    data: rules,
    isLoading: isRulesLoading,
  } = useQuery({
    queryKey: ["risk", "rules"],
    queryFn: async () => {
      const res = await riskApi.getRules();
      return res.data as RiskRule[];
    },
    staleTime: 30_000,
  });

  // リスクステータスの取得
  const {
    data: riskStatus,
    isLoading: isStatusLoading,
  } = useQuery({
    queryKey: ["risk", "status"],
    queryFn: async () => {
      const res = await riskApi.getRiskStatus();
      return res.data as RiskStatus;
    },
    refetchInterval: 15_000,
    staleTime: 10_000,
  });

  const handleEditRule = (rule: RiskRule) => {
    setSelectedRule(rule);
    setIsRuleEditOpen(true);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">リスク管理</h2>
        <p className="text-muted-foreground">リスクルールの設定と監視</p>
      </div>

      {/* リスクステータス概要 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5" />
            リスクステータス
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isStatusLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-8 w-40" />
              <Skeleton className="h-4 w-60" />
            </div>
          ) : riskStatus ? (
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <RiskStatusIcon overall={riskStatus.overall} />
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-medium">総合ステータス</span>
                    <RiskStatusBadge overall={riskStatus.overall} />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-4">
                <div className="p-3 rounded-lg border">
                  <p className="text-sm text-muted-foreground">日次損失率</p>
                  <p className="text-lg font-bold">
                    {riskStatus.daily_loss_pct?.toFixed(2)}%
                  </p>
                </div>
                <div className="p-3 rounded-lg border">
                  <p className="text-sm text-muted-foreground">最大ポジション比率</p>
                  <p className="text-lg font-bold">
                    {riskStatus.max_position_pct?.toFixed(2)}%
                  </p>
                </div>
                <div className="p-3 rounded-lg border">
                  <p className="text-sm text-muted-foreground">オープンポジション数</p>
                  <p className="text-lg font-bold">{riskStatus.open_positions}</p>
                </div>
              </div>

              {/* アラート一覧 */}
              {riskStatus.alerts && riskStatus.alerts.length > 0 && (
                <div className="space-y-2">
                  <h4 className="font-medium flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 text-yellow-500" />
                    アクティブアラート ({riskStatus.alerts.length}件)
                  </h4>
                  {riskStatus.alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className="flex items-start gap-3 p-3 rounded-lg border border-yellow-200 bg-yellow-50"
                    >
                      <AlertTriangle className="h-4 w-4 text-yellow-500 mt-0.5 flex-shrink-0" />
                      <div className="flex-1">
                        <p className="text-sm font-medium">{alert.message}</p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(alert.timestamp).toLocaleString("ja-JP")}
                        </p>
                      </div>
                      <SeverityBadge severity={alert.severity} />
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <p className="text-muted-foreground">リスクステータスを取得できませんでした</p>
          )}
        </CardContent>
      </Card>

      {/* リスクルール一覧 */}
      <Card>
        <CardHeader>
          <CardTitle>リスクルール</CardTitle>
        </CardHeader>
        <CardContent>
          {isRulesLoading ? (
            <div className="space-y-2">
              {[...Array(4)].map((_, i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          ) : !rules || rules.length === 0 ? (
            <p className="text-muted-foreground text-center py-8">
              リスクルールが設定されていません
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ルール名</TableHead>
                  <TableHead>種別</TableHead>
                  <TableHead className="text-right">閾値</TableHead>
                  <TableHead>アクション</TableHead>
                  <TableHead>状態</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rules.map((rule) => (
                  <TableRow key={rule.id}>
                    <TableCell>
                      <div className="font-medium">{rule.name}</div>
                      {rule.description && (
                        <div className="text-xs text-muted-foreground">
                          {rule.description}
                        </div>
                      )}
                    </TableCell>
                    <TableCell>
                      <span className="text-sm font-mono">{rule.rule_type}</span>
                    </TableCell>
                    <TableCell className="text-right font-medium">
                      {rule.threshold}
                    </TableCell>
                    <TableCell>
                      <ActionBadge action={rule.action} />
                    </TableCell>
                    <TableCell>
                      {rule.enabled ? (
                        <Badge className="bg-green-100 text-green-800">有効</Badge>
                      ) : (
                        <Badge variant="secondary">無効</Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleEditRule(rule)}
                      >
                        編集
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* ルール編集ダイアログ */}
      <RuleEditDialog
        rule={selectedRule}
        open={isRuleEditOpen}
        onClose={() => {
          setIsRuleEditOpen(false);
          setSelectedRule(null);
        }}
      />
    </div>
  );
}
