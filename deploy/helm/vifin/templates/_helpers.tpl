{{- define "vifin.labels" -}}
app.kubernetes.io/name: vifin
app.kubernetes.io/part-of: vifin
app.kubernetes.io/version: {{ .Values.image.tag | quote }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end }}

{{- define "vifin.image" -}}
{{ printf "%s:%s" .Values.image.repository .Values.image.tag }}
{{- end }}

{{/* Settings shared by every container that runs the app image. */}}
{{- define "vifin.podSecurity" -}}
automountServiceAccountToken: false
# Without this, the Service named "postgres" injects POSTGRES_PORT=tcp://<ip>:5432, which the app reads as its port.
enableServiceLinks: false
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  seccompProfile: {type: RuntimeDefault}
{{- end }}

{{- define "vifin.containerSecurity" -}}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: [ALL]}
{{- end }}

{{/* Owner credentials: migrations, seed and corpus releases write schema and corpus tables. */}}
{{- define "vifin.ownerEnv" -}}
- {name: POSTGRES_HOST, value: {{ .Values.database.host | quote }}}
- {name: POSTGRES_DB, value: {{ .Values.database.name | quote }}}
- {name: POSTGRES_USER, value: {{ .Values.database.owner | quote }}}
- name: POSTGRES_PASSWORD
  valueFrom: {secretKeyRef: {name: {{ .Values.secrets.owner }}, key: POSTGRES_PASSWORD}}
{{- end }}
