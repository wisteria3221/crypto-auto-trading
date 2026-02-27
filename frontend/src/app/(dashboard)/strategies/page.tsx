"use client";

/**
 * タスク 25.3: 戦略ページ
 *
 * 戦略一覧とパラメータ編集フォームを表示する戦略管理ページ
 */

import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Settings, Play, Pause, AlertCircle } from "lucide-react";
import {
  useStrategies,
  useActivateStrategy,
  useDeactivateStrategy,
  useUpdateStrategyParams,
} from "@/hooks/use-strategies";
import type { Strategy, StrategyParameter } from "@/types/api";

// ---------------------------------------------------------------------------
// ステータスバッジ
// ---------------------------------------------------------------------------

function StatusBadge({ status }: { status: Strategy["status"] }) {
  const config = {
    active: { label: "稼働中", className: "bg-green-500 text-white" },
    inactive: { label: "停止中", className: "bg-gray-400 text-white" },
    paused: { label: "一時停止", className: "bg-yellow-500 text-white" },
    error: { label: "エラー", className: "bg-red-500 text-white" },
  };
  const { label, className } = config[status] ?? { label: status, className: "" };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// パラメータ編集ダイアログ
// ---------------------------------------------------------------------------

interface ParamEditDialogProps {
  strategy: Strategy | null;
  open: boolean;
  onClose: () => void;
}

function ParamEditDialog({ strategy, open, onClose }: ParamEditDialogProps) {
  const [params, setParams] = useState<StrategyParameter[]>(
    strategy?.parameters ?? []
  );
  const updateParams = useUpdateStrategyParams();

  const handleSave = async () => {
    if (!strategy) return;
    await updateParams.mutateAsync({ id: strategy.id, params });
    onClose();
  };

  const handleParamChange = (name: string, value: string) => {
    setParams((prev) =>
      prev.map((p) => {
        if (p.name !== name) return p;
        let parsed: StrategyParameter["value"] = value;
        if (p.type === "int") parsed = parseInt(value, 10);
        else if (p.type === "float") parsed = parseFloat(value);
        else if (p.type === "bool") parsed = value === "true";
        return { ...p, value: parsed };
      })
    );
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>
            パラメータ編集: {strategy?.name}
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          {params.map((param) => (
            <div key={param.name} className="space-y-1">
              <Label htmlFor={param.name}>
                {param.name}
                {param.description && (
                  <span className="text-xs text-muted-foreground ml-2">
                    {param.description}
                  </span>
                )}
              </Label>
              {param.type === "bool" ? (
                <div className="flex items-center gap-2">
                  <Switch
                    id={param.name}
                    checked={Boolean(param.value)}
                    onCheckedChange={(checked) =>
                      handleParamChange(param.name, checked.toString())
                    }
                  />
                  <span className="text-sm">
                    {param.value ? "有効" : "無効"}
                  </span>
                </div>
              ) : (
                <Input
                  id={param.name}
                  type={param.type === "int" || param.type === "float" ? "number" : "text"}
                  value={String(param.value)}
                  onChange={(e) => handleParamChange(param.name, e.target.value)}
                  step={param.type === "float" ? "0.01" : "1"}
                />
              )}
            </div>
          ))}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            キャンセル
          </Button>
          <Button
            onClick={handleSave}
            disabled={updateParams.isPending}
          >
            {updateParams.isPending ? "保存中..." : "保存"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function StrategiesPage() {
  const [selectedStrategy, setSelectedStrategy] = useState<Strategy | null>(null);
  const [isParamDialogOpen, setIsParamDialogOpen] = useState(false);

  const { data: strategies, isLoading, isError } = useStrategies();
  const activateStrategy = useActivateStrategy();
  const deactivateStrategy = useDeactivateStrategy();

  const handleToggleActive = async (strategy: Strategy) => {
    if (strategy.status === "active") {
      await deactivateStrategy.mutateAsync(strategy.id);
    } else {
      await activateStrategy.mutateAsync(strategy.id);
    }
  };

  const handleEditParams = (strategy: Strategy) => {
    setSelectedStrategy(strategy);
    setIsParamDialogOpen(true);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">戦略管理</h2>
        <p className="text-muted-foreground">取引戦略の設定と管理</p>
      </div>

      {/* 戦略一覧 */}
      <Card>
        <CardHeader>
          <CardTitle>戦略一覧</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-2">
              {[...Array(3)].map((_, i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          ) : isError ? (
            <div className="flex items-center gap-2 text-red-500 py-4">
              <AlertCircle className="h-4 w-4" />
              <span>戦略データの取得に失敗しました</span>
            </div>
          ) : !strategies || strategies.length === 0 ? (
            <p className="text-muted-foreground text-center py-8">
              登録された戦略がありません
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>戦略名</TableHead>
                  <TableHead>ステータス</TableHead>
                  <TableHead>銘柄</TableHead>
                  <TableHead>取引所</TableHead>
                  <TableHead>更新日時</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {strategies.map((strategy) => (
                  <TableRow key={strategy.id}>
                    <TableCell>
                      <div className="font-medium">{strategy.name}</div>
                      <div className="text-xs text-muted-foreground">
                        {strategy.description}
                      </div>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={strategy.status} />
                    </TableCell>
                    <TableCell>
                      {strategy.symbols.join(", ")}
                    </TableCell>
                    <TableCell>{strategy.exchange}</TableCell>
                    <TableCell>
                      <span className="text-sm text-muted-foreground">
                        {new Date(strategy.updated_at).toLocaleString("ja-JP")}
                      </span>
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleEditParams(strategy)}
                        >
                          <Settings className="h-4 w-4 mr-1" />
                          パラメータ
                        </Button>
                        <Button
                          size="sm"
                          variant={
                            strategy.status === "active" ? "destructive" : "default"
                          }
                          onClick={() => handleToggleActive(strategy)}
                          disabled={
                            activateStrategy.isPending ||
                            deactivateStrategy.isPending
                          }
                        >
                          {strategy.status === "active" ? (
                            <>
                              <Pause className="h-4 w-4 mr-1" />
                              無効化
                            </>
                          ) : (
                            <>
                              <Play className="h-4 w-4 mr-1" />
                              有効化
                            </>
                          )}
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* パラメータ編集ダイアログ */}
      <ParamEditDialog
        strategy={selectedStrategy}
        open={isParamDialogOpen}
        onClose={() => {
          setIsParamDialogOpen(false);
          setSelectedStrategy(null);
        }}
      />
    </div>
  );
}
