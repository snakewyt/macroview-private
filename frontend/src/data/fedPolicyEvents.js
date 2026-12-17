// Dates are for the named event; adjustment dates are separate FRED observations.
export const fedPolicyEvents = [
  {
    id: 'black-monday', number: 1, date: '1987-10-19', title: '黑色星期一',
    kind: 'market', label: '市场冲击',
    note: '美联储次日表示会提供流动性。按 FRED 的早期历史重建序列，目标利率并不是在股灾当天发生变动。',
    changes: ['1987-11-04'],
    sources: [
      ['美联储历史资料', 'https://www.federalreservehistory.org/essays/stock-market-crash-of-1987'],
      ['FRED 历史重建序列', 'https://fred.stlouisfed.org/series/DFEDTAR'],
    ],
  },
  {
    id: 'lehman', number: 2, date: '2008-09-15', title: '雷曼兄弟申请破产',
    kind: 'bank', label: '金融危机',
    note: '次日议息仍维持 2.00%；10 月 8 日主要央行协调降息，12 月美联储改用目标区间，降至接近零。',
    changes: ['2008-10-08', '2008-12-16'],
    sources: [
      ['美联储危机回顾', 'https://www.federalreserve.gov/newsevents/testimony/alvarez20100901a.htm'],
      ['9 月 16 日声明', 'https://www.federalreserve.gov/newsevents/pressreleases/monetary20080916a.htm'],
      ['10 月 8 日降息声明', 'https://www.federalreserve.gov/newsevents/pressreleases/monetary20081008a.htm'],
    ],
  },
  {
    id: 'covid', number: 3, date: '2020-03-11', title: '新冠疫情被定性为全球大流行',
    kind: 'health', label: '公共卫生',
    note: '美联储在 WHO 定性前已紧急降息一次；随后于 3 月 15 日宣布再降 100 个基点，3 月 16 日生效。',
    changes: ['2020-03-04', '2020-03-16'],
    sources: [
      ['WHO 公告', 'https://www.who.int/news-room/speeches/item/who-director-general-s-opening-remarks-at-the-media-briefing-on-covid-19---11-march-2020'],
      ['美联储金融稳定报告', 'https://www.federalreserve.gov/publications/2020-may-financial-stability-report-overview.htm'],
    ],
  },
  {
    id: 'inflation-2022', number: 4, date: '2022-07-13', title: '美国 CPI 同比升至 9.1%',
    kind: 'inflation', label: '通胀冲击',
    note: '这天公布的是 6 月数据。美联储当时已开启加息，7 月会议又加息 75 个基点；不是这份数据一出才开始加息。',
    changes: ['2022-06-16', '2022-07-28'],
    sources: [
      ['美国劳工统计局发布', 'https://www.bls.gov/news.release/archives/cpi_07132022.htm'],
      ['7 月议息声明', 'https://www.federalreserve.gov/newsevents/pressreleases/monetary20220727a.htm'],
    ],
  },
  {
    id: 'svb', number: 5, date: '2023-03-10', title: '硅谷银行关闭并被接管',
    kind: 'bank', label: '银行业压力',
    note: '美联储开设紧急融资工具缓解流动性压力，但当月仍加息 25 个基点。提供流动性不等于降低政策利率。',
    changes: ['2023-03-23'],
    sources: [
      ['美联储政策行动记录', 'https://www.federalreserve.gov/publications/2023-ar-record-of-policy-actions-of-the-board-of-governors.htm'],
      ['3 月议息声明', 'https://www.federalreserve.gov/newsevents/pressreleases/monetary20230322a.htm'],
    ],
  },
];

export function eventMarkers(events, policy, start, through) {
  return events.filter(event => (!start || event.date >= start) && event.date <= through)
    .flatMap(event => {
      const point = policy.findLast(([day]) => day <= event.date);
      return point ? [{ ...event, rate: point[1] / 100 }] : [];
    });
}
