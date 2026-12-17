import { useRef } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Badge, Button, Switch, dialog, toast } from '@/shared/ui';
import { errorMessage } from '@/shared/api/client';
import { deleteSkill, downloadSkill, setSkillEnabled, uploadSkill } from '../../api/settingsApi';
import { settingsKeys } from '../../api/endpoints';
import { useSkills } from '../../hooks/queries';
import { SKILL_ACCEPT, SKILL_MAX_BYTES, type UonySkill } from '../../model/skills';
import { Loading, LoadError, SettingRow, SettingsCard } from '../common';
import '../../styles/index.css';

/**
 * Configuración → Skills (dueño, 17-12-2026, «como lo hacemos en Claude»). Las skills de Uonify y las del cliente:
 * subir un SKILL.md o el .zip de una skill, activar o desactivar cada una, verla (descargar) y borrar las propias.
 * Uony usa las activas sola cuando encajan, o el cliente las pide escribiendo «/nombre» en el chat.
 */
export function SkillsSection() {
  const query = useSkills();
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const refresh = () => { void client.invalidateQueries({ queryKey: settingsKeys.skills }); };
  const upload = useMutation({
    mutationFn: uploadSkill,
    onSuccess: () => { refresh(); toast.success('Skill guardada. Uony ya la puede usar.'); },
    onError: e => toast.error(errorMessage(e)),
  });
  const toggle = useMutation({
    mutationFn: ({ name, enabled }: { name: string; enabled: boolean }) => setSkillEnabled(name, enabled),
    onSuccess: refresh,
    onError: e => toast.error(errorMessage(e)),
  });
  const remove = useMutation({ mutationFn: deleteSkill, onSuccess: refresh, onError: e => toast.error(errorMessage(e)) });

  const pick = (file: File | undefined) => {
    if (!file) return;
    if (file.size > SKILL_MAX_BYTES) { toast.error('El archivo es demasiado grande (máximo 512 KB).'); return; }
    upload.mutate(file);
  };
  const download = async (skill: UonySkill) => {
    try {
      const blob = await downloadSkill(skill.name);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a'); link.href = url; link.download = `${skill.name}-SKILL.md`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) { toast.error(errorMessage(error)); }
  };

  if (query.isPending) return <Loading />;
  if (!query.data) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  const uonify = query.data.filter(skill => skill.origin === 'uonify');
  const own = query.data.filter(skill => skill.origin === 'own');

  const row = (skill: UonySkill) => (
    <SettingRow key={skill.name} className="uset-skill" title={skill.title}
      badge={<code className="uset-skill-command">/{skill.name}</code>}
      description={<span className="uset-skill-description">{skill.description}</span>}
      actions={<>
        <Button size="sm" variant="ghost" onClick={() => void download(skill)}>Ver</Button>
        {skill.origin === 'own' ? <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={async () => {
          if (await dialog.confirm({ title: 'Borrar skill', description: `Uony dejará de usar «${skill.title}».`, confirmLabel: 'Borrar' })) remove.mutate(skill.name);
        }}>Borrar</Button> : null}
        <Switch checked={skill.enabled} disabled={toggle.isPending}
          label={`${skill.enabled ? 'Desactivar' : 'Activar'} ${skill.title}`}
          onCheckedChange={enabled => toggle.mutate({ name: skill.name, enabled })} />
      </>} />
  );

  return <div className="pim-stack">
    <SettingsCard title="Cómo funcionan"
      description="Instrucciones guardadas para tareas concretas. Uony usa las activas cuando encajan con lo que le pides, o las eliges tú escribiendo / en el chat."
      actions={<>
        <input ref={input} type="file" accept={SKILL_ACCEPT} hidden
          onChange={event => { pick(event.target.files?.[0]); event.target.value = ''; }} />
        <Button variant="primary" icon="upload" loading={upload.isPending} onClick={() => input.current?.click()}>Subir skill</Button>
      </>}>
      <p className="uset-skill-help">Sube un archivo SKILL.md (con name y description en la cabecera) o el .zip de una skill, como en Claude. Una skill solo enseña a Uony a hacer una tarea: no le da permisos nuevos.</p>
    </SettingsCard>
    <SettingsCard title="Tus skills" badge={<Badge>{own.length}</Badge>}>
      {own.length ? own.map(row) : <p className="uset-skill-help">Aún no has subido ninguna. Pulsa «Subir skill» para añadir la primera.</p>}
    </SettingsCard>
    <SettingsCard title="Skills de Uonify" badge={<Badge>{uonify.length}</Badge>}>
      {uonify.map(row)}
    </SettingsCard>
  </div>;
}
