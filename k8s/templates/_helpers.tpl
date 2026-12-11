{{- define "tasks.name" -}}
{{- .Release.Name | trunc 40 | trimSuffix "-" -}}
{{- end -}}

{{- define "tasks.secret" -}}
{{- .Values.postgres.existingSecret | default (printf "%s-postgres" (include "tasks.name" .)) -}}
{{- end -}}

{{- define "tasks.dbEnv" -}}
- name: PGHOST
  value: {{ include "tasks.name" . }}-postgres
- name: PGPORT
  value: {{ .Values.postgres.port | quote }}
- name: PGDATABASE
  value: {{ .Values.postgres.database | quote }}
- name: PGUSER
  value: {{ .Values.postgres.username | quote }}
- name: PGPASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "tasks.secret" . }}
      key: password
{{- end -}}

{{- define "tasks.pullSecrets" -}}
{{- with .Values.imagePullSecrets }}
imagePullSecrets:
{{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}
