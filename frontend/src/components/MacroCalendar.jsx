import '../styles/macroSurprise.css';

const SURPRISE_LABELS = { above: '超预期', inline: '符合预期', below: '低于预期' };

const marketValue = (n, unit) => unit === '%' ? n + '%' : n + ' ' + unit;
const marketDelta = (n, unit) => (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n) + ' ' + unit;

const REGION_LABEL = { CN: '中国', US: '美国', JP: '日本', EU: '欧元区', GB: '英国' };
const countdownText = (days) => days === 0 ? '今天' : days === 1 ? '明天' : `${days} 天后`;

function SourceLink({ url, children }) {
  return <a href={url} target="_blank" rel="noreferrer">{children}</a>;
}

function EventRow({ event: ev }) {
  const released = ev.status === 'released';
  const surprise = released && ev.surprise;
  const pending = ev.status === 'pending_result';
  const estimated = ev.date_kind === 'estimated';
  const status = released ? '已公布' : pending ? '待补结果' : estimated ? '预计窗口' : '官方日程';
  const importance = ev.impact === '高' ? 'high' : ev.impact === '低' ? 'low' : 'med';
  const conclusion = ev.conclusion || (pending ? '结果待补录。' : estimated ? ev.note : '暂无可核实的市场共识。');
  return (
    <article data-importance={importance} className={`calendar-row${ev.category === 'rate' ? ' is-rate' : ''}`}>
      <div className="calendar-date-col">
        <time className="calendar-date" dateTime={ev.date}>{ev.date}</time>
        {ev.time && <span className="calendar-event-time">{ev.time}</span>}
        {!ev.time && !estimated && <span className="calendar-event-time">具体时间未定</span>}
        {!released && !pending && (
          <span className={`calendar-countdown${ev.days_away <= 3 ? ' soon' : ''}`}>{countdownText(ev.days_away)}</span>
        )}
      </div>
      <div className="calendar-body">
        <div className="calendar-title-row">
          <span className={'region-pill region-' + (ev.region || 'CN').toLowerCase()}>{REGION_LABEL[ev.region] || ev.region}</span>
          <span className={released || (!pending && !estimated) ? 'rate-pill' : 'estimate-pill'}>{status}</span>
          <span className="impact-pill"><span aria-hidden="true" className="impact-dot" />{ev.impact || '中'}重要度</span>
        </div>
        <h4 className="calendar-title">{ev.title}</h4>
        {surprise && (
          <div className="calendar-surprise">
            <span className="calendar-surprise-badge" data-result={surprise.status}>{SURPRISE_LABELS[surprise.status]}</span>
            <span><strong>{surprise.metric}</strong>：实际 {marketValue(surprise.actual, surprise.unit)} · 会前预期 {marketValue(surprise.expectation, surprise.unit)}</span>
          </div>
        )}
        {conclusion && (
          <div className="calendar-bubble">
            <span className="calendar-bubble-label">结论</span>
            <p>{conclusion}</p>
          </div>
        )}
        {Boolean(surprise || ev.previous || ev.actual || ev.reaction || ev.forecast?.length || ev.sources?.length) && (
          <details className="calendar-details">
            <summary>数据与来源</summary>
            <dl className="calendar-facts">
              {surprise ? (
                <div><dt>比较口径</dt><dd>
                  {surprise.metric} · 差值 {marketDelta(surprise.difference, surprise.difference_unit)}。
                  <SourceLink url={surprise.source_url}>{surprise.source_label}</SourceLink>{' · '}{surprise.as_of_label}
                  {' · '}<SourceLink url={surprise.actual_source_url}>官方首次公布</SourceLink>
                </dd></div>
              ) : released ? (
                <div><dt>预期比较</dt><dd>未录入可核实的同口径会前市场共识，不作判断。</dd></div>
              ) : null}
              {ev.previous && <div><dt>前值</dt><dd>{ev.previous}</dd></div>}
              {ev.forecast?.map((item) => (
                <div key={item.label}>
                  <dt>{item.url ? <SourceLink url={item.url}>{item.label}</SourceLink> : item.label}</dt>
                  <dd>{item.text}{item.as_of && <small>（{item.as_of}）</small>}</dd>
                </div>
              ))}
              {!released && !pending && !ev.forecast?.length && <div><dt>市场预期</dt><dd>暂无可核实共识</dd></div>}
              {ev.actual && <div><dt>实际结果</dt><dd>{ev.actual}</dd></div>}
              {ev.reaction && <div><dt>市场反应</dt><dd>{ev.reaction}</dd></div>}
            </dl>
            {!!ev.sources?.length && (
              <div className="calendar-sources">来源：{ev.sources.map((source) => (
                <SourceLink key={source.url} url={source.url}>{source.label}</SourceLink>
              ))}</div>
            )}
          </details>
        )}
      </div>
    </article>
  );
}

export default function MacroCalendar({ events = [], recentEvents = [], asOf }) {
  return (
    <section id="sec-events" className="calendar-panel">
      <div className="section-title">
        📅 七、宏观事件日历
        <span className="section-note">北京时间 · 预期为来源所示时点的快照，不是实时定价</span>
      </div>
      {asOf && <p className="calendar-note">结果与预期更新至 {asOf.slice(0, 16).replace('T', ' ')}</p>}
      {[
        ['过去 14 天：结果与影响', recentEvents, '暂未录入已发生的重点事件。'],
        ['即将发生：市场预期', events, '近期暂无宏观事件。'],
      ].map(([title, rows, empty]) => (
        <div className="calendar-group" key={title}>
          <h3>{title}</h3>
          <div className="calendar-list">
            {rows.length ? rows.map((ev) => (
              <EventRow key={`${ev.id || ev.title}-${ev.date}`} event={ev} />
            )) : <p className="bull-empty">{empty}</p>}
          </div>
        </div>
      ))}
    </section>
  );
}
