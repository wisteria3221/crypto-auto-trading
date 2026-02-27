"use client";

/**
 * タスク 25.8: システム設定ページ
 *
 * 通知設定と取引所設定を編集するシステム設定ページ
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import {
  Bell,
  Building2,
  Save,
  CheckCircle,
  AlertCircle,
} from "lucide-react";
import { settingsApi } from "@/lib/api-client";
import type {
  SystemSettings,
  NotificationSettings,
  ExchangeSettings,
} from "@/types/api";

// ---------------------------------------------------------------------------
// 通知設定フォーム
// ---------------------------------------------------------------------------

function NotificationSettingsForm({
  settings,
  isLoading,
}: {
  settings: NotificationSettings | undefined;
  isLoading: boolean;
}) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<NotificationSettings>(
    settings ?? {
      slack_webhook_url: "",
      slack_channel: "",
      notify_on_fill: true,
      notify_on_error: true,
      notify_on_risk_halt: true,
    }
  );

  const updateMutation = useMutation({
    mutationFn: (data: NotificationSettings) =>
      settingsApi.updateNotificationSettings(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await updateMutation.mutateAsync(form);
  };

  if (isLoading) {
    return (
      <div className="space-y-4">
        {[...Array(5)].map((_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  }

  return (
    <form onSubmit={handleSave} className="space-y-6">
      {/* Slack設定 */}
      <div className="space-y-4">
        <h3 className="text-base font-semibold flex items-center gap-2">
          <Bell className="h-4 w-4" />
          Slack通知設定
        </h3>

        <div className="space-y-1">
          <Label htmlFor="slack_webhook_url">
            Slack Webhook URL
          </Label>
          <Input
            id="slack_webhook_url"
            type="url"
            placeholder="https://hooks.slack.com/services/..."
            value={form.slack_webhook_url ?? ""}
            onChange={(e) =>
              setForm((f) => ({ ...f, slack_webhook_url: e.target.value }))
            }
          />
        </div>

        <div className="space-y-1">
          <Label htmlFor="slack_channel">Slackチャンネル</Label>
          <Input
            id="slack_channel"
            placeholder="#trading-alerts"
            value={form.slack_channel ?? ""}
            onChange={(e) =>
              setForm((f) => ({ ...f, slack_channel: e.target.value }))
            }
          />
        </div>
      </div>

      {/* 通知設定 */}
      <div className="space-y-3">
        <h3 className="text-base font-semibold">通知イベント設定</h3>

        <div className="flex items-center justify-between p-3 rounded-lg border">
          <div>
            <p className="font-medium text-sm">注文約定通知</p>
            <p className="text-xs text-muted-foreground">注文が約定したときに通知する</p>
          </div>
          <Switch
            checked={form.notify_on_fill}
            onCheckedChange={(v) => setForm((f) => ({ ...f, notify_on_fill: v }))}
          />
        </div>

        <div className="flex items-center justify-between p-3 rounded-lg border">
          <div>
            <p className="font-medium text-sm">エラー通知</p>
            <p className="text-xs text-muted-foreground">システムエラーが発生したときに通知する</p>
          </div>
          <Switch
            checked={form.notify_on_error}
            onCheckedChange={(v) =>
              setForm((f) => ({ ...f, notify_on_error: v }))
            }
          />
        </div>

        <div className="flex items-center justify-between p-3 rounded-lg border">
          <div>
            <p className="font-medium text-sm">リスク停止通知</p>
            <p className="text-xs text-muted-foreground">
              リスク管理によって取引が停止されたときに通知する
            </p>
          </div>
          <Switch
            checked={form.notify_on_risk_halt}
            onCheckedChange={(v) =>
              setForm((f) => ({ ...f, notify_on_risk_halt: v }))
            }
          />
        </div>
      </div>

      <div className="flex items-center gap-3">
        <Button type="submit" disabled={updateMutation.isPending}>
          {updateMutation.isPending ? (
            "保存中..."
          ) : (
            <>
              <Save className="h-4 w-4 mr-2" />
              保存
            </>
          )}
        </Button>
        {updateMutation.isSuccess && (
          <span className="flex items-center gap-1 text-sm text-green-600">
            <CheckCircle className="h-4 w-4" />
            保存しました
          </span>
        )}
        {updateMutation.isError && (
          <span className="flex items-center gap-1 text-sm text-red-600">
            <AlertCircle className="h-4 w-4" />
            保存に失敗しました
          </span>
        )}
      </div>
    </form>
  );
}

// ---------------------------------------------------------------------------
// 取引所設定フォーム
// ---------------------------------------------------------------------------

function ExchangeSettingsForm({
  exchangeSettings,
  isLoading,
}: {
  exchangeSettings: ExchangeSettings[] | undefined;
  isLoading: boolean;
}) {
  const queryClient = useQueryClient();
  const [forms, setForms] = useState<ExchangeSettings[]>(
    exchangeSettings ?? [
      {
        exchange: "coincheck",
        api_key: "",
        api_secret: "",
        sandbox: false,
        enabled: true,
      },
    ]
  );
  const [savingExchange, setSavingExchange] = useState<string | null>(null);

  const updateMutation = useMutation({
    mutationFn: ({ exchange, data }: { exchange: string; data: ExchangeSettings }) =>
      settingsApi.updateExchangeSettings(exchange, data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      setSavingExchange(null);
    },
  });

  const handleSave = async (form: ExchangeSettings) => {
    setSavingExchange(form.exchange);
    await updateMutation.mutateAsync({ exchange: form.exchange, data: form });
  };

  const updateForm = (exchange: string, updates: Partial<ExchangeSettings>) => {
    setForms((prev) =>
      prev.map((f) => (f.exchange === exchange ? { ...f, ...updates } : f))
    );
  };

  if (isLoading) {
    return (
      <div className="space-y-4">
        {[...Array(4)].map((_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {forms.map((form) => (
        <div key={form.exchange} className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold flex items-center gap-2">
              <Building2 className="h-4 w-4" />
              {form.exchange.charAt(0).toUpperCase() + form.exchange.slice(1)}
            </h3>
            <div className="flex items-center gap-2">
              {form.enabled ? (
                <Badge className="bg-green-100 text-green-800">有効</Badge>
              ) : (
                <Badge variant="secondary">無効</Badge>
              )}
              <Switch
                checked={form.enabled}
                onCheckedChange={(v) =>
                  updateForm(form.exchange, { enabled: v })
                }
              />
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor={`${form.exchange}-api-key`}>
                APIキー
              </Label>
              <Input
                id={`${form.exchange}-api-key`}
                type="password"
                placeholder="APIキーを入力..."
                value={form.api_key ?? ""}
                onChange={(e) =>
                  updateForm(form.exchange, { api_key: e.target.value })
                }
              />
            </div>

            <div className="space-y-1">
              <Label htmlFor={`${form.exchange}-api-secret`}>
                APIシークレット
              </Label>
              <Input
                id={`${form.exchange}-api-secret`}
                type="password"
                placeholder="APIシークレットを入力..."
                value={form.api_secret ?? ""}
                onChange={(e) =>
                  updateForm(form.exchange, { api_secret: e.target.value })
                }
              />
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Switch
              id={`${form.exchange}-sandbox`}
              checked={form.sandbox}
              onCheckedChange={(v) =>
                updateForm(form.exchange, { sandbox: v })
              }
            />
            <Label htmlFor={`${form.exchange}-sandbox`}>
              サンドボックスモード (テスト用)
            </Label>
          </div>

          <Button
            onClick={() => handleSave(form)}
            disabled={updateMutation.isPending && savingExchange === form.exchange}
          >
            {updateMutation.isPending && savingExchange === form.exchange ? (
              "保存中..."
            ) : (
              <>
                <Save className="h-4 w-4 mr-2" />
                {form.exchange}設定を保存
              </>
            )}
          </Button>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function SettingsPage() {
  // システム設定の取得
  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: async () => {
      const res = await settingsApi.getSettings();
      return res.data as SystemSettings;
    },
    staleTime: 60_000,
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">設定</h2>
        <p className="text-muted-foreground">システム設定と取引所接続</p>
      </div>

      <Tabs defaultValue="notifications">
        <TabsList>
          <TabsTrigger value="notifications">
            <Bell className="h-4 w-4 mr-2" />
            通知設定
          </TabsTrigger>
          <TabsTrigger value="exchanges">
            <Building2 className="h-4 w-4 mr-2" />
            取引所設定
          </TabsTrigger>
        </TabsList>

        {/* 通知設定タブ */}
        <TabsContent value="notifications" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>通知設定</CardTitle>
            </CardHeader>
            <CardContent>
              <NotificationSettingsForm
                settings={settings?.notification}
                isLoading={isLoading}
              />
            </CardContent>
          </Card>
        </TabsContent>

        {/* 取引所設定タブ */}
        <TabsContent value="exchanges" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>取引所設定</CardTitle>
            </CardHeader>
            <CardContent>
              <ExchangeSettingsForm
                exchangeSettings={settings?.exchanges}
                isLoading={isLoading}
              />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
