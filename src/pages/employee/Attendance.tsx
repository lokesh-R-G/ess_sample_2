import React, { useEffect, useMemo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronLeft, ChevronRight, Clock, CheckCircle2, XCircle, Coffee, Calendar as CalendarIcon, Briefcase } from 'lucide-react';
import { GlassCard, StatusBadge } from '../../components/ui';
import { DashboardLayout } from '../../components/layout';
import { format, addMonths, subMonths, startOfMonth, endOfMonth, eachDayOfInterval, getDay, isToday } from 'date-fns';
import { AttendanceRecord, getMyAttendance } from '../../services/attendanceService';
import { formatTimeIST } from '../../utils/datetime';
import { extractPermissionDisplay } from '../../utils/attendanceDisplay';

const statusConfig: Record<string, { bg: string; text: string; icon: React.ElementType; label: string }> = {
  'present': { bg: 'bg-emerald-100', text: 'text-emerald-700', icon: CheckCircle2, label: 'Present' },
  'present (no out)': { bg: 'bg-emerald-100', text: 'text-emerald-700', icon: CheckCircle2, label: 'Present (No Out)' },
  'absent': { bg: 'bg-red-100', text: 'text-red-700', icon: XCircle, label: 'Absent' },
  'half day': { bg: 'bg-yellow-100', text: 'text-yellow-700', icon: Clock, label: 'Half Day' },
  'leave': { bg: 'bg-amber-100', text: 'text-amber-700', icon: CalendarIcon, label: 'Leave' },
  'weekoff': { bg: 'bg-blue-100', text: 'text-blue-700', icon: Coffee, label: 'Week Off' },
  'holiday': { bg: 'bg-indigo-100', text: 'text-indigo-700', icon: Coffee, label: 'Holiday' },
  'on duty': { bg: 'bg-yellow-100', text: 'text-yellow-700', icon: Briefcase, label: 'OD' },
  'partial': { bg: 'bg-yellow-100', text: 'text-yellow-700', icon: Clock, label: 'Partial' },
};

export const Attendance: React.FC = () => {
  const [currentDate, setCurrentDate] = useState(new Date());
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const loadAttendance = async () => {
      try {
        setError('');
        setIsLoading(true);
        const fromDate = format(startOfMonth(currentDate), 'yyyy-MM-dd');
        const toDate = format(endOfMonth(currentDate), 'yyyy-MM-dd');
        const response = await getMyAttendance(fromDate, toDate);
        setRecords(response.records);
      } catch (loadError) {
        setError(loadError instanceof Error ? loadError.message : 'Unable to load attendance');
      } finally {
        setIsLoading(false);
      }
    };

    loadAttendance();
  }, [currentDate]);

  const attendanceMap = useMemo(
    () => new Map(records.map((record) => [record.date, record])),
    [records],
  );

  const getAttendanceForDate = (date: Date) => attendanceMap.get(format(date, 'yyyy-MM-dd'));

  const prevMonth = () => setCurrentDate(subMonths(currentDate, 1));
  const nextMonth = () => setCurrentDate(addMonths(currentDate, 1));
  const weekDays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  const monthStart = startOfMonth(currentDate);
  const monthEnd = endOfMonth(currentDate);
  const daysInMonth = eachDayOfInterval({ start: monthStart, end: monthEnd });
  const startDay = getDay(monthStart);

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {error ? <GlassCard className="p-4 border border-red-200 bg-red-50 text-red-700">{error}</GlassCard> : null}

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {Object.entries(statusConfig).map(([key, config]) => {
            const count = records.filter((a) => (a.status?.toLowerCase() ?? 'absent') === key).length;
            return (
              <motion.div
                key={key}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Object.keys(statusConfig).indexOf(key) * 0.05 }}
              >
                <GlassCard className="p-4">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg ${config.bg}`}>
                      <config.icon className={`w-5 h-5 ${config.text}`} />
                    </div>
                    <div>
                      <p className="text-2xl font-bold text-neutral-900">{count}</p>
                      <p className="text-xs text-neutral-500">{config.label}</p>
                    </div>
                  </div>
                </GlassCard>
              </motion.div>
            );
          })}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <motion.div className="lg:col-span-2" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
            <GlassCard className="p-6">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h2 className="text-xl font-semibold text-neutral-900">Attendance Calendar</h2>
                  <p className="text-sm text-neutral-500">Click on a day to view details</p>
                </div>
                <div className="flex items-center gap-3">
                  <motion.button onClick={prevMonth} className="p-2 rounded-lg bg-neutral-100 hover:bg-neutral-200 border border-neutral-200 transition-colors" whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}>
                    <ChevronLeft className="w-5 h-5 text-neutral-600" />
                  </motion.button>
                  <span className="text-lg font-medium text-neutral-900 min-w-[140px] text-center">{format(currentDate, 'MMMM yyyy')}</span>
                  <motion.button onClick={nextMonth} className="p-2 rounded-lg bg-neutral-100 hover:bg-neutral-200 border border-neutral-200 transition-colors" whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}>
                    <ChevronRight className="w-5 h-5 text-neutral-600" />
                  </motion.button>
                </div>
              </div>

              <div className="grid grid-cols-7 gap-2 mb-2">
                {weekDays.map((day) => (
                  <div key={day} className="text-center text-xs font-semibold text-primary-600 uppercase py-2">{day}</div>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-2">
                {[...Array(startDay)].map((_, i) => <div key={`empty-${i}`} className="aspect-square" />)}
                {daysInMonth.map((day, index) => {
                  const isFuture = day > new Date();
                  const attendance = getAttendanceForDate(day);
                  const status = isFuture ? 'future' : (attendance?.status?.toLowerCase() ?? 'absent');
                  const isSelected = selectedDate && format(day, 'yyyy-MM-dd') === format(selectedDate, 'yyyy-MM-dd');

                  return (
                    <motion.button
                      key={day.toISOString()}
                      className={`aspect-square rounded-lg flex flex-col items-center justify-center relative transition-all ${isSelected ? 'ring-2 ring-primary-500 bg-primary-50' : isToday(day) ? 'bg-primary-50 border border-primary-300' : 'hover:bg-neutral-100'} bg-white border border-neutral-200`}
                      onClick={() => setSelectedDate(day)}
                      initial={{ opacity: 0, scale: 0.9 }}
                      animate={{ opacity: 1, scale: 1 }}
                      transition={{ delay: index * 0.01 }}
                      whileHover={{ scale: 1.05 }}
                    >
                      <span className={`text-sm font-medium ${isToday(day) ? 'text-primary-600' : 'text-neutral-900'}`}>{format(day, 'd')}</span>
                      {!isFuture && (
                        <div className={`w-1.5 h-1.5 rounded-full mt-1 ${status.includes('present') ? 'bg-emerald-500' : status === 'absent' ? 'bg-red-500' : status === 'half day' ? 'bg-yellow-500' : status === 'leave' ? 'bg-amber-500' : status === 'od' ? 'bg-purple-500' : 'bg-blue-500'}`} />
                      )}
                    </motion.button>
                  );
                })}
              </div>

              <div className="flex flex-wrap items-center gap-4 mt-6 pt-4 border-t border-neutral-200">
                {Object.entries(statusConfig).map(([key, config]) => (
                  <div key={key} className="flex items-center gap-2">
                    <div className={`w-3 h-3 rounded-full ${config.bg}`} />
                    <span className="text-xs text-neutral-600">{config.label}</span>
                  </div>
                ))}
              </div>
            </GlassCard>
          </motion.div>

          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }}>
            <GlassCard className="p-6">
              <h3 className="text-lg font-semibold text-neutral-900 mb-4">Day Details</h3>
              <AnimatePresence mode="wait">
                {isLoading ? (
                  <div className="text-sm text-neutral-500">Loading attendance...</div>
                ) : selectedDate ? (
                  (() => {
                    const isFuture = selectedDate > new Date();
                    if (isFuture) {
                      return <div className="text-sm text-neutral-500">No attendance data for future dates.</div>;
                    }

                    const attendance = getAttendanceForDate(selectedDate);
                    if (!attendance) {
                      return <div className="text-sm text-neutral-500">No attendance found for this date.</div>;
                    }
                    const status = attendance.status?.toLowerCase() ?? 'absent';
                    
                    const inTimeStr = attendance.inTime || attendance.firstIn;
                    const outTimeStr = attendance.outTime || attendance.lastOut;
                    const computedHours = attendance.workHours;

                    return (
                      <motion.div key={selectedDate.toISOString()} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} className="space-y-4">
                        <div className="text-center p-4 rounded-xl bg-primary-50 border border-primary-200">
                          <p className="text-2xl font-bold text-neutral-900">{format(selectedDate, 'd')}</p>
                          <p className="text-sm text-neutral-600">{format(selectedDate, 'EEEE, MMMM yyyy')}</p>
                        </div>
                        <div className="flex flex-wrap items-center justify-center gap-2">
                          <StatusBadge
                            status={status.includes('present') ? 'success' : status === 'absent' ? 'error' : (status === 'leave' || status === 'half day') ? 'warning' : status === 'od' ? 'purple' : 'info'}
                            label={attendance.status || 'ABSENT'}
                          />
                          {attendance.specialDayType === 'Sudden Holiday' ? (
                            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-100 text-blue-800 border border-blue-200">
                              Holiday — Sudden Holiday{attendance.specialDayName ? ` (${attendance.specialDayName})` : ''}
                            </span>
                          ) : attendance.specialDayType === 'Sudden Shift Change' ? (
                            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-100 text-indigo-800 border border-indigo-200">
                              Sudden Shift ({attendance.actualStartTime || '-'} - {attendance.actualEndTime || '-'}){attendance.specialDayName ? ` (${attendance.specialDayName})` : ''}
                            </span>
                          ) : attendance.specialDayType === 'Sudden Cutoff' ? (
                            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 border border-amber-200">
                              Special Cutoff ({attendance.expectedWorkingHours ?? 4.0}h expected)
                            </span>
                          ) : null}
                          {(attendance.isLate || (attendance.lateMinutes && attendance.lateMinutes > 0)) ? (
                            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-orange-100 text-orange-700 border border-orange-200">
                              Late ({attendance.lateMinutes}m)
                            </span>
                          ) : null}
                        </div>
                        <div className="text-sm text-neutral-600 space-y-2">
                          <div className="flex items-center justify-between">
                            <span>Status</span>
                            <span className="font-medium text-neutral-900 capitalize">{attendance.status || 'Absent'}</span>
                          </div>
                          
                          {attendance.isManualOverride ? (
                            <div className="flex items-center justify-between">
                              <span>Source</span>
                              <span className="font-medium text-blue-600 bg-blue-50 px-2 py-0.5 rounded text-xs border border-blue-200">Manual Correction</span>
                            </div>
                          ) : (
                            <>
                              <div className="flex items-center justify-between">
                                <span>In Time</span>
                                <span className="font-medium text-neutral-900">{formatTimeIST(inTimeStr)}</span>
                              </div>
                              <div className="flex items-center justify-between">
                                <span>Out Time</span>
                                <span className="font-medium text-neutral-900">{formatTimeIST(outTimeStr)}</span>
                              </div>
                              {attendance.sources && attendance.sources.length > 0 && (
                                <div className="flex items-center justify-between">
                                  <span>Source</span>
                                  <span className="font-medium text-neutral-900">
                                    {attendance.sources.length === 1 && attendance.sources[0] === 'MOBILE'
                                      ? 'Mobile Punch'
                                      : attendance.sources.includes('MOBILE')
                                      ? `Mixed (${attendance.sources.join(', ')})`
                                      : attendance.sources.join(', ')}
                                  </span>
                                </div>
                              )}
                            </>
                          )}
                        </div>
                        {(status.includes('present') || status === 'half day' || status === 'od' || status === 'partial' || attendance.lopHours || attendance.isManualOverride) && (
                          <div className="space-y-3">
                            {!attendance.isManualOverride && (
                              <>
                            <div className="flex items-center justify-between p-3 rounded-lg bg-neutral-50 border border-neutral-200">
                              <div className="flex items-center gap-2">
                                <Clock className="w-4 h-4 text-emerald-600" />
                                <span className="text-sm text-neutral-600">Check In</span>
                              </div>
                              <span className="text-sm font-medium text-neutral-900">
                                {inTimeStr ? formatTimeIST(inTimeStr) : <span className="text-red-500 font-semibold">Missing</span>}
                              </span>
                            </div>
                            <div className="flex items-center justify-between p-3 rounded-lg bg-neutral-50 border border-neutral-200">
                              <div className="flex items-center gap-2">
                                <Clock className="w-4 h-4 text-red-600" />
                                <span className="text-sm text-neutral-600">Check Out</span>
                              </div>
                              <span className="text-sm font-medium text-neutral-900">
                                {outTimeStr ? formatTimeIST(outTimeStr) : <span className="text-red-500 font-semibold">Missing</span>}
                              </span>
                            </div>
                            {(!inTimeStr || !outTimeStr) && (inTimeStr || outTimeStr) && (
                              <div className="flex flex-col gap-2 p-3 rounded-lg bg-red-50 border border-red-200">
                                <div className="flex items-center gap-2 text-red-700">
                                  <span className="text-sm font-bold">⚠ Missing Punch</span>
                                </div>
                                <a 
                                  href={`/leave?tab=misspunch&date=${format(selectedDate, 'yyyy-MM-dd')}`}
                                  className="text-sm text-center font-medium bg-red-600 hover:bg-red-700 text-white py-1.5 px-3 rounded transition-colors"
                                >
                                  Apply Miss Punch
                                </a>
                              </div>
                            )}
                            </>
                            )}
                            
                            {computedHours !== undefined && computedHours > 0 && (
                              <div className="flex items-center justify-between p-3 rounded-lg bg-primary-50 border border-primary-200">
                                <div className="flex items-center gap-2"><Clock className="w-4 h-4 text-primary-600" /><span className="text-sm text-neutral-600">Working Hours</span></div>
                                <span className="text-sm font-semibold text-primary-600">{computedHours.toFixed(2)} hrs</span>
                              </div>
                            )}
                            
                            {attendance.lateMinutes ? (
                              <div className="flex items-center justify-between p-3 rounded-lg bg-red-50 border border-red-200">
                                <span className="text-sm text-red-600">Late Duration</span>
                                <span className="text-sm font-semibold text-red-700">{attendance.lateMinutes} mins</span>
                              </div>
                            ) : null}
                            
                            {attendance.earlyOutMinutes ? (
                              <div className="flex items-center justify-between p-3 rounded-lg bg-orange-50 border border-orange-200">
                                <span className="text-sm text-orange-700">Early Out Duration</span>
                                <span className="text-sm font-semibold text-orange-800">{attendance.earlyOutMinutes} mins</span>
                              </div>
                            ) : null}
                            
                            {attendance.lopHours ? (
                              <div className="flex flex-col gap-1 p-3 rounded-lg bg-purple-50 border border-purple-200">
                                <div className="flex items-center justify-between">
                                  <span className="text-sm text-purple-700">LOP Triggered</span>
                                  <span className="text-sm font-semibold text-purple-800">{attendance.lopHours.toFixed(2)} hrs</span>
                                </div>
                                {attendance.lopReason && (
                                  <span className="text-xs text-purple-600">Reason: {attendance.lopReason}</span>
                                )}
                              </div>
                            ) : null}

                            {(() => {
                              const perm = extractPermissionDisplay(attendance);
                              if (!perm.status) return null;
                              return (
                                <div className="flex items-center justify-between p-3 rounded-lg bg-blue-50 border border-blue-200">
                                  <span className="text-sm text-blue-700">Permission</span>
                                  {perm.isApplied ? (
                                    <span className="text-sm font-semibold text-blue-800">
                                      Permission Applied ({perm.appliedMinutes} mins)
                                    </span>
                                  ) : perm.isOutsideShift ? (
                                    <span className="text-sm font-semibold text-amber-800">
                                      Approved (Outside Shift: {perm.outsideShiftMinutes} mins)
                                    </span>
                                  ) : (
                                    <span className="text-sm font-semibold text-neutral-700">
                                      {perm.status}
                                    </span>
                                  )}
                                </div>
                              );
                            })()}
                            
                            {attendance.isManualOverride && (inTimeStr || outTimeStr) && (
                                <div className="mt-4 pt-4 border-t border-neutral-200 space-y-2">
                                  <h4 className="text-xs font-semibold text-neutral-500 uppercase">Original Punches</h4>
                                  <div className="flex justify-between text-xs text-neutral-600">
                                    <span>In Time</span>
                                    <span className="font-medium text-neutral-900">{formatTimeIST(inTimeStr)}</span>
                                  </div>
                                  <div className="flex justify-between text-xs text-neutral-600">
                                    <span>Out Time</span>
                                    <span className="font-medium text-neutral-900">{formatTimeIST(outTimeStr)}</span>
                                  </div>
                                </div>
                            )}
                            
                            {(attendance.scheduleType || attendance.scheduleSource) && (
                              <div className="mt-4 pt-4 border-t border-neutral-200 space-y-2">
                                <h4 className="text-xs font-semibold text-neutral-500 uppercase">Schedule Snapshot</h4>
                                <div className="flex justify-between text-xs text-neutral-600">
                                  <span>Type</span>
                                  <span className="font-medium text-neutral-900">{attendance.scheduleType}</span>
                                </div>
                                <div className="flex justify-between text-xs text-neutral-600">
                                  <span>Source</span>
                                  <span className="font-medium text-neutral-900">{attendance.scheduleSource}</span>
                                </div>
                                {attendance.actualStartTime && attendance.actualEndTime && (
                                  <div className="flex justify-between text-xs text-neutral-600">
                                    <span>Effective Timings</span>
                                    <span className="font-medium text-neutral-900">
                                      {formatTimeIST(attendance.actualStartTime)} - {formatTimeIST(attendance.actualEndTime)}
                                    </span>
                                  </div>
                                )}
                              </div>
                            )}
                            
                            {(attendance.engineVersion || attendance.processedAt) && (
                              <div className="mt-4 pt-4 border-t border-neutral-200 space-y-1">
                                <h4 className="text-[10px] font-semibold text-neutral-400 uppercase">Audit Snapshot</h4>
                                <div className="text-[10px] text-neutral-400 flex flex-col">
                                  <span>Engine: {attendance.engineVersion || 'N/A'}</span>
                                  <span>Processed: {attendance.processedAt ? new Date(attendance.processedAt).toLocaleString() : 'N/A'}</span>
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </motion.div>
                    );
                  })()
                ) : (
                  <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-center py-8">
                    <CalendarIcon className="w-12 h-12 text-neutral-300 mx-auto mb-3" />
                    <p className="text-sm text-neutral-500">Select a day to view details</p>
                  </motion.div>
                )}
              </AnimatePresence>
            </GlassCard>
          </motion.div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Attendance;
