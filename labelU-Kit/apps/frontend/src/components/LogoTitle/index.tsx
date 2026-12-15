import styled from 'styled-components';
import { useTranslation } from '@labelu/i18n';
import { FlexLayout } from '@labelu/components-react';

import BrandLogo from '../BrandLogo';

const Description = styled.span`
  text-align: center;
  color: var(--color-text-secondary);
`;

const LogoTitle = () => {
  const { t } = useTranslation();
  return (
    <FlexLayout flex="column" items="center" gap="1rem">
      <BrandLogo />
      <Description>
        <div>{t('hetuDescription')}</div>
        <div>{t('hetuKeywords')}</div>
      </Description>
    </FlexLayout>
  );
};
export default LogoTitle;
