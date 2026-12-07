import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/Screen';
import { useStore } from '@/store/StoreProvider';
import { startLogin } from '@/auth';
import { getLoyaltyStatus, loyaltyProgram } from '@/loyalty-config';
import { radii } from '@/theme';

const green = '#1C7021';
const lime = '#ACC70D';

export default function PointsPage() {
  const router = useRouter();
  const { authenticated, sessionLoading } = useStore();
  const { currentLevel, nextLevel, progress, pointsRemaining } = getLoyaltyStatus(loyaltyProgram.balance, loyaltyProgram.levels);

  return <Screen>
    <View style={styles.page}>
      <Pressable style={styles.back} onPress={() => router.replace('/')} accessibilityRole="button" accessibilityLabel="Volver a la tienda">
        <Ionicons name="arrow-back" size={18} color={green} />
        <Text style={styles.backText}>Volver a la tienda</Text>
      </Pressable>

      <View style={styles.intro}>
        <View style={styles.headingIcon}><Ionicons name="star" size={22} color={green} /></View>
        <View style={styles.headingCopy}>
          <Text style={styles.eyebrow}>TU MANDAITO</Text>
          <Text style={styles.title}>Tus puntos</Text>
          <Text style={styles.subtitle}>Suma puntos con tus compras y pagos a tiempo</Text>
        </View>
      </View>

      <View style={styles.balanceCard}>
        <View style={styles.balanceTop}>
          <View>
            <Text style={styles.balanceLabel}>SALDO ACTUAL</Text>
            <View style={styles.balanceValueRow}>
              <Text style={styles.balanceValue}>{loyaltyProgram.balance == null ? '—' : loyaltyProgram.balance.toLocaleString('es-VE')}</Text>
              <Text style={styles.balanceUnit}>puntos</Text>
            </View>
          </View>
          <View style={styles.balanceIcon}><Ionicons name="sparkles" size={24} color={green} /></View>
        </View>
        <View style={styles.balanceDivider} />
        <View style={styles.balanceFoot}>
          <Ionicons name="information-circle-outline" size={16} color="#eef7cf" />
          <Text style={styles.balanceNote}>{loyaltyProgram.balance == null ? 'El saldo aparecerá cuando se configure y conecte el programa.' : 'Puntos disponibles en tu cuenta.'}</Text>
        </View>
      </View>

      {!authenticated && !sessionLoading ? <View style={styles.loginNotice}>
        <View style={styles.noticeIcon}><Ionicons name="person-outline" size={18} color={green} /></View>
        <View style={styles.noticeCopy}><Text style={styles.noticeTitle}>Consulta tus puntos</Text><Text style={styles.noticeText}>Inicia sesión para asociar la consulta a tu cuenta.</Text></View>
        <Pressable onPress={() => void startLogin()} style={styles.loginButton} accessibilityRole="button"><Text style={styles.loginButtonText}>Entrar</Text></Pressable>
      </View> : null}

      <View style={styles.sectionHeader}>
        <View><Text style={styles.sectionTitle}>Niveles del programa</Text><Text style={styles.sectionSubtitle}>Avanza según las reglas configuradas</Text></View>
        <Ionicons name="trophy-outline" size={21} color={green} />
      </View>

      <View style={styles.progressCard}>
        <View style={styles.progressTop}>
          <View style={styles.progressCopy}>
            <Text style={styles.progressLabel}>{currentLevel ? `Nivel actual · ${currentLevel.name}` : 'Nivel actual por configurar'}</Text>
            <Text style={styles.progressValue}>{nextLevel ? `Próximo nivel · ${nextLevel.name}` : currentLevel ? 'Nivel más alto alcanzado' : 'Progreso por configurar'}</Text>
          </View>
        <Text style={styles.progressPercent}>{progress == null ? '—' : `${Math.round(progress * 100)}%`}</Text>
        </View>
        <View style={styles.progressTrack}><View style={[styles.progressFill, { width: `${Math.max(0, Math.min(1, progress ?? 0)) * 100}%` }]} /></View>
        <Text style={styles.progressHint}>{pointsRemaining != null
          ? `Te faltan ${pointsRemaining.toLocaleString('es-VE')} puntos para alcanzar ${nextLevel?.name}.`
          : currentLevel && !nextLevel
            ? `Ya alcanzaste el nivel ${currentLevel.name}.`
            : 'El nivel actual, la meta y el avance se mostrarán al conectar las reglas del programa.'}</Text>
      </View>

      <View style={styles.levelList}>
        {loyaltyProgram.levels.map((level, index) => {
          const isCurrent = level.id === currentLevel?.id;
          const accents = [green, lime, '#8AA10A'];
          return <View key={level.id} style={[styles.levelCard, isCurrent && styles.levelCardCurrent, { borderLeftColor: accents[index] }]}>
            <View style={[styles.levelIcon, { backgroundColor: index === 1 ? '#f4f8df' : '#edf5e8' }]}>
              <Ionicons name={index === 2 ? 'diamond-outline' : index === 1 ? 'ribbon-outline' : 'leaf-outline'} size={21} color={accents[index]} />
            </View>
            <View style={styles.levelCopy}>
              <View style={styles.levelTitleRow}><Text style={styles.levelName}>{level.name}</Text>{isCurrent ? <Text style={styles.currentBadge}>TU NIVEL</Text> : null}</View>
              <Text style={styles.levelMeta}>{level.pointsRequired == null ? 'Meta: por configurar' : `${level.pointsRequired.toLocaleString('es-VE')} puntos para alcanzar`}</Text>
              <Text style={styles.levelReward}>{level.creditReward == null ? 'Créditos al alcanzar: por configurar' : `Créditos al alcanzar: ${level.creditReward.toLocaleString('es-VE')}`}</Text>
            </View>
            {isCurrent ? <Ionicons name="checkmark-circle" size={21} color={green} /> : <Ionicons name="ellipse-outline" size={20} color="#c9d4c7" />}
          </View>;
        })}
      </View>

      <View style={styles.historyHeader}>
        <View><Text style={styles.sectionTitle}>Historial de puntos</Text><Text style={styles.sectionSubtitle}>Puntos ganados y canjeados</Text></View>
        <Ionicons name="time-outline" size={21} color={green} />
      </View>
      <View style={styles.historyCard}>
        {loyaltyProgram.history.length ? loyaltyProgram.history.map((entry, index) => <View key={entry.id} style={[styles.historyRow, index < loyaltyProgram.history.length - 1 && styles.historyRowBorder]}>
          <View style={[styles.historyIcon, entry.kind === 'earned' ? styles.earnedIcon : styles.redeemedIcon]}><Ionicons name={entry.kind === 'earned' ? 'add' : 'remove'} size={19} color={green} /></View>
          <View style={styles.historyCopy}><Text style={styles.historyTitle}>{entry.title}</Text><Text style={styles.historyDate}>{entry.date}</Text></View>
          <Text style={[styles.historyPoints, entry.kind === 'earned' ? styles.earnedPoints : styles.redeemedPoints]}>{entry.kind === 'earned' ? '+' : '−'}{entry.points.toLocaleString('es-VE')}</Text>
        </View>) : <View style={styles.emptyHistory}>
          <View style={styles.emptyIcon}><Ionicons name="receipt-outline" size={21} color={green} /></View>
          <Text style={styles.emptyTitle}>Aún no hay movimientos</Text>
          <Text style={styles.emptyText}>El historial aparecerá aquí cuando el programa registre puntos ganados o canjeados.</Text>
        </View>}
      </View>

      <View style={styles.configNotice}>
        <Ionicons name="settings-outline" size={16} color={green} />
        <Text style={styles.configText}>El saldo, las reglas de acumulación, los umbrales, los créditos y el historial deben venir de la configuración vigente del programa.</Text>
      </View>
    </View>
  </Screen>;
}

const styles = StyleSheet.create({
  page: { width: '100%', maxWidth: 680, alignSelf: 'center', paddingTop: 14, paddingBottom: 34, gap: 18 },
  back: { minHeight: 40, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 7, paddingHorizontal: 4 },
  backText: { color: green, fontSize: 12, fontWeight: '800' },
  intro: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingTop: 2 },
  headingIcon: { width: 50, height: 50, alignItems: 'center', justifyContent: 'center', borderRadius: 16, backgroundColor: '#edf5d1' },
  headingCopy: { flex: 1, minWidth: 0 },
  eyebrow: { color: green, fontSize: 9, fontWeight: '900', letterSpacing: 1.1 },
  title: { marginTop: 3, color: green, fontSize: 26, lineHeight: 30, fontWeight: '900', letterSpacing: -0.5 },
  subtitle: { marginTop: 4, color: '#5c6b60', fontSize: 11, lineHeight: 16 },
  balanceCard: { gap: 15, padding: 18, borderRadius: 22, backgroundColor: green },
  balanceTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  balanceLabel: { color: '#e8f1db', fontSize: 9, fontWeight: '900', letterSpacing: 1.2 },
  balanceValueRow: { flexDirection: 'row', alignItems: 'baseline', gap: 8, marginTop: 5 },
  balanceValue: { color: '#fff', fontSize: 35, lineHeight: 40, fontWeight: '900' },
  balanceUnit: { color: '#eff6dc', fontSize: 12, fontWeight: '700' },
  balanceIcon: { width: 46, height: 46, alignItems: 'center', justifyContent: 'center', borderRadius: 15, backgroundColor: lime },
  balanceDivider: { height: 1, backgroundColor: '#ffffff38' },
  balanceFoot: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  balanceNote: { flex: 1, color: '#eff6dc', fontSize: 10, lineHeight: 15 },
  loginNotice: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, borderWidth: 1, borderColor: '#e2ebd8', borderRadius: 16, backgroundColor: '#fbfdf8' },
  noticeIcon: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center', borderRadius: 12, backgroundColor: '#edf5e8' },
  noticeCopy: { flex: 1, minWidth: 0 },
  noticeTitle: { color: green, fontSize: 11, fontWeight: '900' },
  noticeText: { marginTop: 3, color: '#647268', fontSize: 9, lineHeight: 13 },
  loginButton: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 13, borderRadius: 11, backgroundColor: lime },
  loginButtonText: { color: green, fontSize: 10, fontWeight: '900' },
  sectionHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 3 },
  sectionTitle: { color: green, fontSize: 16, fontWeight: '900' },
  sectionSubtitle: { marginTop: 3, color: '#708075', fontSize: 10, lineHeight: 15 },
  progressCard: { gap: 10, padding: 14, borderWidth: 1, borderColor: '#e6eddc', borderRadius: 17, backgroundColor: '#fbfdf7' },
  progressTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  progressCopy: { flex: 1 },
  progressLabel: { color: green, fontSize: 10, fontWeight: '800' },
  progressValue: { marginTop: 3, color: '#4e5d52', fontSize: 12, fontWeight: '800' },
  progressPercent: { color: green, fontSize: 14, fontWeight: '900' },
  progressTrack: { height: 9, overflow: 'hidden', borderRadius: radii.pill, backgroundColor: '#e9eedf' },
  progressFill: { height: '100%', borderRadius: radii.pill, backgroundColor: lime },
  progressHint: { color: '#69766d', fontSize: 9, lineHeight: 14 },
  levelList: { gap: 9 },
  levelCard: { minHeight: 82, flexDirection: 'row', alignItems: 'center', gap: 11, padding: 12, borderWidth: 1, borderLeftWidth: 4, borderColor: '#e8ede5', borderRadius: 16, backgroundColor: '#fff' },
  levelCardCurrent: { borderColor: green, backgroundColor: '#f7fbf0' },
  levelIcon: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 13 },
  levelCopy: { flex: 1, minWidth: 0, gap: 4 },
  levelTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  levelName: { color: green, fontSize: 12, fontWeight: '900' },
  currentBadge: { paddingHorizontal: 7, paddingVertical: 3, borderRadius: radii.pill, backgroundColor: '#eaf3d4', color: green, fontSize: 7, fontWeight: '900' },
  levelMeta: { color: '#68766b', fontSize: 9 },
  levelReward: { color: '#3f5b45', fontSize: 9, fontWeight: '700' },
  historyHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 4 },
  historyCard: { overflow: 'hidden', borderWidth: 1, borderColor: '#e8ede5', borderRadius: 18, backgroundColor: '#fff' },
  historyRow: { minHeight: 66, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12 },
  historyRowBorder: { borderBottomWidth: 1, borderBottomColor: '#edf1eb' },
  historyIcon: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center', borderRadius: 12 },
  earnedIcon: { backgroundColor: '#edf5e8' },
  redeemedIcon: { backgroundColor: '#f5f6ec' },
  historyCopy: { flex: 1, minWidth: 0 },
  historyTitle: { color: '#24382b', fontSize: 10, fontWeight: '800' },
  historyDate: { marginTop: 3, color: '#718075', fontSize: 9 },
  historyPoints: { fontSize: 12, fontWeight: '900' },
  earnedPoints: { color: green },
  redeemedPoints: { color: '#69766d' },
  emptyHistory: { alignItems: 'center', paddingHorizontal: 18, paddingVertical: 24 },
  emptyIcon: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: '#edf5e8' },
  emptyTitle: { marginTop: 9, color: green, fontSize: 11, fontWeight: '900' },
  emptyText: { maxWidth: 280, marginTop: 5, color: '#718075', fontSize: 9, lineHeight: 14, textAlign: 'center' },
  configNotice: { flexDirection: 'row', gap: 8, paddingHorizontal: 2 },
  configText: { flex: 1, color: '#718075', fontSize: 9, lineHeight: 14 },
});
